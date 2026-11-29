import json
from pathlib import Path
from threading import Lock
from typing import Literal, Optional

from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, ConfigDict, field_validator

from task_summary import filter_tasks_by_status, summarize_statuses


app = FastAPI(title="Workflow Tracker API")

SAMPLE_FILE = Path(__file__).with_name("tasks.json")
TaskStatus = Literal["pending", "in_progress", "done"]


def read_sample_tasks():
    """Read the initial synthetic tasks from the local sample file."""
    with SAMPLE_FILE.open(encoding="utf-8") as file:
        return json.load(file)


# Temporary storage: initialized once per API process.
_tasks = read_sample_tasks()
_task_store_lock = Lock()


def snapshot_tasks():
    """Copy the current tasks while the store is locked."""
    with _task_store_lock:
        return [task.copy() for task in _tasks]


class TaskCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str

    @field_validator("title")
    @classmethod
    def clean_title(cls, value):
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Title must not be blank")
        return cleaned


class TaskStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: TaskStatus


@app.get("/tasks")
def get_tasks(status: Optional[TaskStatus] = None):
    tasks = snapshot_tasks()

    if status is not None:
        return filter_tasks_by_status(tasks, status)

    return tasks


@app.get("/summary")
def get_summary():
    return summarize_statuses(snapshot_tasks())


@app.get("/tasks/{task_id}")
def get_task(task_id: int):
    with _task_store_lock:
        for task in _tasks:
            if task["id"] == task_id:
                return task.copy()

    raise HTTPException(status_code=404, detail="Task not found")


@app.post("/tasks", status_code=status.HTTP_201_CREATED)
def create_task(task_input: TaskCreate):
    with _task_store_lock:
        next_id = max((task["id"] for task in _tasks), default=0) + 1
        task = {
            "id": next_id,
            "title": task_input.title,
            "status": "pending",
        }
        _tasks.append(task)
        return task.copy()


@app.patch("/tasks/{task_id}")
def update_task_status(task_id: int, task_input: TaskStatusUpdate):
    with _task_store_lock:
        for task in _tasks:
            if task["id"] == task_id:
                task["status"] = task_input.status
                return task.copy()

    raise HTTPException(status_code=404, detail="Task not found")
