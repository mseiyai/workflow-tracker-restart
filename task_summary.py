import json
from pathlib import Path


STATUSES = ("pending", "in_progress", "done")


def summarize_statuses(tasks):
    """Return a count for each supported task status."""
    counts = {status: 0 for status in STATUSES}

    for task in tasks:
        status = task["status"]
        if status not in counts:
            raise ValueError(f"Unsupported task status: {status}")
        counts[status] += 1

    return counts

def filter_tasks_by_status(tasks, requested_status):
    """Return tasks with the requested supported status, preserving order."""
    if requested_status not in STATUSES:
        raise ValueError(f"Unsupported task status: {requested_status}")

    return [task for task in tasks if task["status"] == requested_status]

def main():
    sample_file = Path(__file__).with_name("tasks.json")

    with sample_file.open(encoding="utf-8") as file:
        tasks = json.load(file)

    counts = summarize_statuses(tasks)

    for status, count in counts.items():
        print(f"{status}: {count}")


if __name__ == "__main__":
    main()