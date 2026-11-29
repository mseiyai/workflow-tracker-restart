import unittest
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from threading import Event
from unittest.mock import patch

from fastapi.testclient import TestClient

import api
from api import app


SAMPLE_TASKS = [
    {"id": 1, "title": "Prepare quotation", "status": "pending"},
    {"id": 2, "title": "Pack notebooks", "status": "in_progress"},
    {"id": 3, "title": "Send catalogue", "status": "done"},
]


class TaskApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.tasks = deepcopy(SAMPLE_TASKS)
        self.tasks_patch = patch("api._tasks", self.tasks)
        self.tasks_patch.start()
        self.addCleanup(self.tasks_patch.stop)
        self.addCleanup(self.client.close)

    def test_get_all_tasks(self):
        response = self.client.get("/tasks")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), SAMPLE_TASKS)

    def test_filter_tasks_by_status(self):
        response = self.client.get("/tasks", params={"status": "pending"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [SAMPLE_TASKS[0]])

    def test_filtered_read_keeps_snapshot_during_status_update(self):
        selected = Event()
        resume_read = Event()
        filter_tasks = api.filter_tasks_by_status

        def pause_after_selection(tasks, status):
            result = filter_tasks(tasks, status)
            selected.set()
            if not resume_read.wait(timeout=5):
                raise AssertionError("PATCH did not complete while the GET was paused")
            return result

        def read_pending():
            with TestClient(app) as client:
                return client.get("/tasks", params={"status": "pending"})

        with (
            patch("api.filter_tasks_by_status", side_effect=pause_after_selection),
            ThreadPoolExecutor(max_workers=1) as executor,
        ):
            pending = executor.submit(read_pending)
            try:
                self.assertTrue(selected.wait(timeout=5), "GET did not select tasks")
                updated = self.client.patch("/tasks/1", json={"status": "done"})
                self.assertEqual(updated.status_code, 200)
                self.assertEqual(updated.json()["status"], "done")
            finally:
                resume_read.set()
            response = pending.result(timeout=5)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [SAMPLE_TASKS[0]])
        self.assertEqual(
            self.client.get("/tasks", params={"status": "pending"}).json(), []
        )

    def test_invalid_status_returns_422(self):
        response = self.client.get("/tasks", params={"status": "cancelled"})

        self.assertEqual(response.status_code, 422)

    def test_get_existing_task(self):
        response = self.client.get("/tasks/2")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), SAMPLE_TASKS[1])

    def test_missing_task_returns_404(self):
        response = self.client.get("/tasks/999")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {"detail": "Task not found"})

    def test_non_integer_task_id_returns_422(self):
        response = self.client.get("/tasks/not-a-number")

        self.assertEqual(response.status_code, 422)

    def test_summary(self):
        response = self.client.get("/summary")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {"pending": 1, "in_progress": 1, "done": 1},
        )

    def test_create_task_trims_title_and_defaults_to_pending(self):
        response = self.client.post(
            "/tasks",
            json={"title": "  Prepare school quotation  "},
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            response.json(),
            {
                "id": 4,
                "title": "Prepare school quotation",
                "status": "pending",
            },
        )

        tasks_response = self.client.get("/tasks")
        self.assertIn(response.json(), tasks_response.json())

        pending = self.client.get("/tasks", params={"status": "pending"})
        self.assertEqual(pending.json(), [SAMPLE_TASKS[0], response.json()])
        self.assertEqual(
            self.client.get("/summary").json(),
            {"pending": 2, "in_progress": 1, "done": 1},
        )

    def test_concurrent_creates_have_independently_addressable_ids(self):
        first_allocated = Event()
        second_ready = Event()
        store_lock = api._task_store_lock
        first_title = "Pack sample pencils"
        second_title = "Count sample folders"

        def observe_lock_entry():
            if store_lock.locked():
                second_ready.set()
            store_lock.acquire()

        class CoordinatedTasks(list):
            def append(self, task):
                # Hold the first insert until the second request reaches either
                # the held lock or, without the lock, its own insert.
                if task["title"] == first_title:
                    first_allocated.set()
                    if not second_ready.wait(timeout=5):
                        raise AssertionError("Second create did not reach the store")
                else:
                    second_ready.set()
                super().append(task)

        with (
            patch("api._tasks", CoordinatedTasks(self.tasks)),
            patch("api._task_store_lock") as observed_lock,
            ThreadPoolExecutor(max_workers=2) as executor,
        ):
            observed_lock.__enter__.side_effect = observe_lock_entry
            observed_lock.__exit__.side_effect = lambda *_: store_lock.release()

            def post_task(title):
                with TestClient(app) as client:
                    return client.post("/tasks", json={"title": title})

            first = executor.submit(post_task, first_title)
            self.assertTrue(
                first_allocated.wait(timeout=5), "First create did not allocate an ID"
            )
            second = executor.submit(post_task, second_title)
            first_response = first.result(timeout=5)
            second_response = second.result(timeout=5)

            self.assertEqual(first_response.status_code, 201)
            self.assertEqual(second_response.status_code, 201)
            first_task = first_response.json()
            second_task = second_response.json()
            self.assertNotEqual(first_task["id"], second_task["id"])

            for task, title in ((first_task, first_title), (second_task, second_title)):
                self.assertEqual(task["title"], title)
                self.assertEqual(self.client.get(f"/tasks/{task['id']}").json(), task)

            updated = self.client.patch(
                f"/tasks/{second_task['id']}", json={"status": "done"}
            )
            self.assertEqual(updated.status_code, 200)
            self.assertEqual(updated.json(), {**second_task, "status": "done"})
            self.assertEqual(
                self.client.get(f"/tasks/{first_task['id']}").json(), first_task
            )

    def test_create_rejects_blank_title(self):
        response = self.client.post("/tasks", json={"title": "   "})

        self.assertEqual(response.status_code, 422)

    def test_create_rejects_non_string_title(self):
        response = self.client.post("/tasks", json={"title": 123})

        self.assertEqual(response.status_code, 422)

    def test_update_task_status(self):
        response = self.client.patch(
            "/tasks/1",
            json={"status": "in_progress"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "in_progress")
        self.assertEqual(
            self.client.get("/tasks/1").json()["status"],
            "in_progress",
        )
        pending = self.client.get("/tasks", params={"status": "pending"})
        in_progress = self.client.get("/tasks", params={"status": "in_progress"})
        self.assertEqual(pending.json(), [])
        self.assertEqual(in_progress.json(), [response.json(), SAMPLE_TASKS[1]])
        self.assertEqual(
            self.client.get("/summary").json(),
            {"pending": 0, "in_progress": 2, "done": 1},
        )

    def test_update_rejects_invalid_status(self):
        response = self.client.patch(
            "/tasks/1",
            json={"status": "cancelled"},
        )

        self.assertEqual(response.status_code, 422)

    def test_update_missing_task_returns_404(self):
        response = self.client.patch(
            "/tasks/999",
            json={"status": "done"},
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {"detail": "Task not found"})

    def test_create_rejects_client_supplied_id(self):
        response = self.client.post(
            "/tasks",
            json={"id": 99, "title": "Prepare quotation"},
        )

        self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main()
