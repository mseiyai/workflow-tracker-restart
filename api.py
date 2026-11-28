import json
from pathlib import Path
from typing import Literal, Optional

from fastapi import FastAPI, HTTPException

from task_summary import filter_tasks_by_status, summarize_statuses


app = FastAPI(title="Workflow Tracker API")

SAMPLE_FILE = Path(__file__).with_name("tasks.json")
TaskStatus = Literal["pending", "in_progress", "done"]


def load_tasks():
    """Read the synthetic task list from the local sample file."""
    with SAMPLE_FILE.open(encoding="utf-8") as file:
        return json.load(file)


@app.get("/tasks")
def get_tasks(status: Optional[TaskStatus] = None):
    tasks = load_tasks()

    if status is not None:
        return filter_tasks_by_status(tasks, status)

    return tasks


@app.get("/summary")
def get_summary():
    return summarize_statuses(load_tasks())


@app.get("/tasks/{task_id}")
def get_task(task_id: int):
    for task in load_tasks():
        if task["id"] == task_id:
            return task

    raise HTTPException(status_code=404, detail="Task not found")