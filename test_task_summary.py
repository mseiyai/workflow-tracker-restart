import unittest

from task_summary import summarize_statuses


class SummarizeStatusesTests(unittest.TestCase):
    def test_empty_tasks_have_zero_counts(self):
        self.assertEqual(
            summarize_statuses([]),
            {"pending": 0, "in_progress": 0, "done": 0},
        )

    def test_counts_tasks_by_status(self):
        tasks = [
            {"id": 1, "title": "Prepare quotation", "status": "pending"},
            {"id": 2, "title": "Pack notebooks", "status": "in_progress"},
            {"id": 3, "title": "Send catalogue", "status": "done"},
            {"id": 4, "title": "Check stock", "status": "pending"},
        ]

        self.assertEqual(
            summarize_statuses(tasks),
            {"pending": 2, "in_progress": 1, "done": 1},
        )

    def test_rejects_unknown_status(self):
        tasks = [
            {"id": 1, "title": "Prepare quotation", "status": "cancelled"},
        ]

        with self.assertRaises(ValueError):
            summarize_statuses(tasks)

    def test_missing_statuses_have_zero_counts(self):
        tasks = [
            {"id": 1, "title": "Prepare quotation", "status": "pending"},
            {"id": 2, "title": "Check stock", "status": "pending"},
        ]

        self.assertEqual(
            summarize_statuses(tasks),
            {"pending": 2, "in_progress": 0, "done": 0},
        )

if __name__ == "__main__":
    unittest.main()