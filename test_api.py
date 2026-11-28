import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from api import app


SAMPLE_TASKS = [
    {"id": 1, "title": "Prepare quotation", "status": "pending"},
    {"id": 2, "title": "Pack notebooks", "status": "in_progress"},
    {"id": 3, "title": "Send catalogue", "status": "done"},
]


class TaskApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.tasks_patch = patch("api.load_tasks", return_value=SAMPLE_TASKS)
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


if __name__ == "__main__":
    unittest.main()