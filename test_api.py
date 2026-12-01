"""HTTP integration tests against the separately migrated Lesson 8 test database."""

import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import delete, event, select
from sqlalchemy.orm import Session, sessionmaker

import task_repository
from api import create_app
from models import Task


if os.environ.get("WORKFLOW_TRACKER_TEST_TARGET", "lesson8") == "ci":
    from ci_target import CI_TARGET as TEST_TARGET
    from ci_target import create_ci_engine as create_test_engine
else:
    from lesson8_target import TEST_TARGET
    from lesson8_target import create_verified_engine

    def create_test_engine():
        return create_verified_engine(TEST_TARGET)


class TaskApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if TEST_TARGET.variable not in os.environ:
            raise unittest.SkipTest(f"Set {TEST_TARGET.variable} to run PostgreSQL tests")
        cls.engine = create_test_engine()
        cls.addClassCleanup(cls.engine.dispose)
        with cls.engine.connect() as connection:
            if connection.scalar(select(Task.id).limit(1)) is not None:
                raise RuntimeError("Integration tests require an empty tasks table")

    def setUp(self):
        self.prefix = f"Lesson 8 test {uuid4().hex} "
        self.titles = []
        self.addCleanup(self.clean_records)
        self.app = self.new_app()
        self.client = self.enter_client(self.app)

    def new_app(self):
        # Each app gets an independent engine with the same test-only checks.
        return create_app(create_test_engine)

    def enter_client(self, app, **kwargs):
        client = TestClient(app, **kwargs).__enter__()
        self.addCleanup(client.__exit__, None, None, None)
        return client

    def title(self, label):
        title = self.prefix + label
        self.titles.append(title)
        return title

    def clean_records(self):
        if not self.titles:
            return
        # The engine verifies the live target before starting this transaction.
        with self.engine.begin() as connection:
            connection.execute(delete(Task).where(Task.title.in_(self.titles)))

    def seed(self):
        tasks = [
            Task(title=self.title("Prepare quotation"), status="pending"),
            Task(title=self.title("Pack notebooks"), status="in_progress"),
            Task(title=self.title("Send catalogue"), status="done"),
        ]
        with Session(self.engine, expire_on_commit=False) as session, session.begin():
            session.add_all(tasks)
        return [{"id": task.id, "title": task.title, "status": task.status} for task in tasks]

    def test_reads_filter_and_summary(self):
        tasks = self.seed()
        self.assertEqual(self.client.get("/tasks").json(), tasks)
        self.assertEqual(self.client.get("/tasks?status=pending").json(), tasks[:1])
        self.assertEqual(self.client.get(f"/tasks/{tasks[1]['id']}").json(), tasks[1])
        self.assertEqual(
            self.client.get("/summary").json(),
            {"pending": 1, "in_progress": 1, "done": 1},
        )

    def test_empty_reads_and_totals(self):
        self.assertEqual(self.client.get("/tasks").json(), [])
        self.assertEqual(
            self.client.get("/summary").json(),
            {"pending": 0, "in_progress": 0, "done": 0},
        )

    def test_create_and_update(self):
        tasks = self.seed()
        title = self.title("Prepare school quotation")
        response = self.client.post("/tasks", json={"title": f"  {title}  "})
        self.assertEqual(response.status_code, 201)
        created = response.json()
        self.assertEqual(created, {"id": created["id"], "title": title, "status": "pending"})
        self.assertEqual(self.client.get("/tasks?status=pending").json(), [tasks[0], created])

        path = f"/tasks/{created['id']}"
        updated = {**created, "status": "in_progress"}
        response = self.client.patch(path, json={"status": "in_progress"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), updated)
        self.assertEqual(self.client.get(path).json(), updated)
        self.assertEqual(self.client.get("/tasks?status=pending").json(), tasks[:1])
        self.assertEqual(self.client.get("/tasks?status=in_progress").json(), [tasks[1], updated])
        self.assertEqual(
            self.client.get("/summary").json(),
            {"pending": 1, "in_progress": 2, "done": 1},
        )

    def test_validation_leaves_database_unchanged(self):
        tasks = self.seed()
        title = self.title("Invalid create")
        requests = [
            ("GET", "/tasks?status=cancelled", {}),
            ("GET", "/tasks/not-a-number", {}),
            ("POST", "/tasks", {"json": {"title": " \t\n "}}),
            ("POST", "/tasks", {"json": {"title": 123}}),
            ("POST", "/tasks", {"json": {"title": title + "\x00"}}),
            ("POST", "/tasks", {"json": {"title": title, "id": 99}}),
            ("PATCH", f"/tasks/{tasks[0]['id']}", {"json": {"status": "cancelled"}}),
        ]
        for method, path, kwargs in requests:
            with self.subTest(method=method, path=path, kwargs=kwargs):
                self.assertEqual(self.client.request(method, path, **kwargs).status_code, 422)
        self.assertEqual(self.client.get("/tasks").json(), tasks)

    def test_missing_record(self):
        for response in (
            self.client.get("/tasks/-1"),
            self.client.patch("/tasks/-1", json={"status": "done"}),
        ):
            self.assertEqual(response.status_code, 404)
            self.assertEqual(response.json(), {"detail": "Task not found"})

    def test_filtered_read_keeps_selected_values_during_update(self):
        pending = self.seed()[0]
        selected, resume = Event(), Event()
        list_tasks = task_repository.list_tasks

        def pause_after_selection(session, status):
            tasks = list_tasks(session, status)
            selected.set()
            if not resume.wait(timeout=5):
                raise AssertionError("Update did not finish")
            return tasks

        with (
            patch("task_repository.list_tasks", side_effect=pause_after_selection),
            ThreadPoolExecutor(max_workers=1) as executor,
        ):
            read = executor.submit(self.client.get, "/tasks?status=pending")
            try:
                self.assertTrue(selected.wait(timeout=5))
                response = self.client.patch(f"/tasks/{pending['id']}", json={"status": "done"})
                self.assertEqual(response.status_code, 200)
            finally:
                resume.set()
            self.assertEqual(read.result(timeout=5).json(), [pending])
        self.assertEqual(self.client.get("/tasks?status=pending").json(), [])

    def test_concurrent_creates_have_unique_ids(self):
        titles = [self.title("Pack pencils"), self.title("Count folders")]
        both_writing = Barrier(2, timeout=5)
        create = task_repository.create_task

        def concurrent_create(session, title):
            both_writing.wait()
            return create(session, title)

        def post(title):
            return self.client.post("/tasks", json={"title": title})

        with (
            patch("task_repository.create_task", side_effect=concurrent_create),
            ThreadPoolExecutor(max_workers=2) as executor,
        ):
            responses = list(executor.map(post, titles))
        self.assertEqual([response.status_code for response in responses], [201, 201])
        tasks = [response.json() for response in responses]
        self.assertNotEqual(tasks[0]["id"], tasks[1]["id"])
        for task, title in zip(tasks, titles):
            self.assertEqual(task["title"], title)
            self.assertEqual(self.client.get(f"/tasks/{task['id']}").json(), task)

    def test_failed_write_rolls_back_after_real_insert(self):
        title = self.title("Roll back this insert")
        invalid_title = self.title("Constraint violation")
        app = self.new_app()
        client = self.enter_client(app, raise_server_exceptions=False)
        sessions = app.state.session_factory
        flushed = []

        @event.listens_for(sessions, "before_commit")
        def force_database_failure(session):
            task = next(iter(session.new))
            session.flush()
            flushed.append(task.id)
            session.add(Task(title=invalid_title, status="cancelled"))

        response = client.post("/tasks", json={"title": title})
        self.assertEqual(response.status_code, 500)
        self.assertEqual(len(flushed), 1)
        self.assertEqual(self.client.get(f"/tasks/{flushed[0]}").status_code, 404)
        self.assertEqual(self.client.get("/tasks").json(), [])

    def test_committed_task_survives_app_and_engine_restart(self):
        title = self.title("Remember this task")
        with TestClient(self.new_app()) as first:
            response = first.post("/tasks", json={"title": title})
            self.assertEqual(response.status_code, 201)
            task = response.json()
        with TestClient(self.new_app()) as restarted:
            self.assertEqual(restarted.get(f"/tasks/{task['id']}").json(), task)

    def test_requests_open_and_close_independent_sessions(self):
        opened, closed = [], []

        class TrackedSession(Session):
            def __init__(self, **kwargs):
                super().__init__(**kwargs)
                opened.append(self)

            def close(self):
                super().close()
                closed.append(self)

        bind = self.app.state.session_factory.kw["bind"]
        self.app.state.session_factory = sessionmaker(bind=bind, class_=TrackedSession)
        self.assertEqual(self.client.get("/tasks").status_code, 200)
        self.assertEqual(self.client.get("/tasks/-1").status_code, 404)
        self.assertEqual(len(opened), 2)
        self.assertIsNot(opened[0], opened[1])
        self.assertEqual(closed, opened)
        self.assertTrue(all(not session.in_transaction() for session in closed))


if __name__ == "__main__":
    ci_mode = os.environ.get("WORKFLOW_TRACKER_TEST_TARGET") == "ci"
    if os.environ.get("GITHUB_ACTIONS") == "true" and not ci_mode:
        raise SystemExit("WORKFLOW_TRACKER_TEST_TARGET must be ci in GitHub Actions")
    if TEST_TARGET.variable not in os.environ:
        raise SystemExit(f"{TEST_TARGET.variable} must be set")
    result = unittest.main(exit=False).result
    if ci_mode and (result.skipped or result.testsRun == 0):
        raise SystemExit("CI requires PostgreSQL integration tests to run without skips")
    raise SystemExit(0 if result.wasSuccessful() else 1)
