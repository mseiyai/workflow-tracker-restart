from contextlib import asynccontextmanager
import os
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, FastAPI, HTTPException, status
from pydantic import BaseModel, ConfigDict, field_validator
from sqlalchemy.orm import Session, sessionmaker

import task_repository
from compose_target import create_compose_engine
from database import get_session
from lesson8_target import APP_TARGET, create_verified_engine


router = APIRouter()
TaskStatus = Literal["pending", "in_progress", "done"]
RequestSession = Annotated[Session, Depends(get_session)]


def create_runtime_engine():
    mode = os.environ.get("WORKFLOW_TRACKER_MODE", "local")
    if mode == "local":
        return create_verified_engine(APP_TARGET)
    if mode == "compose":
        return create_compose_engine()
    raise RuntimeError("WORKFLOW_TRACKER_MODE must be local or compose")


def create_app(engine_factory=None):
    @asynccontextmanager
    async def lifespan(application):
        engine = (create_runtime_engine if engine_factory is None else engine_factory)()
        try:
            application.state.session_factory = sessionmaker(
                bind=engine, expire_on_commit=False
            )
            yield
        finally:
            engine.dispose()

    application = FastAPI(title="Workflow Tracker API", lifespan=lifespan)
    application.include_router(router)
    return application


class TaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    status: TaskStatus


class TaskCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str

    @field_validator("title")
    @classmethod
    def clean_title(cls, value):
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Title must not be blank")
        if "\x00" in cleaned:
            raise ValueError("Title must not contain a null character")
        return cleaned


class TaskStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: TaskStatus


@router.get("/tasks", response_model=list[TaskResponse])
def get_tasks(session: RequestSession, status: TaskStatus | None = None):
    return task_repository.list_tasks(session, status)


@router.get("/summary")
def get_summary(session: RequestSession):
    return task_repository.status_counts(session)


@router.get("/tasks/{task_id}", response_model=TaskResponse)
def get_task(task_id: int, session: RequestSession):
    task = task_repository.get_task(session, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@router.post("/tasks", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
def create_task(task_input: TaskCreate, session: RequestSession):
    return task_repository.create_task(session, task_input.title)


@router.patch("/tasks/{task_id}", response_model=TaskResponse)
def update_task_status(task_id: int, task_input: TaskStatusUpdate, session: RequestSession):
    task = task_repository.update_status(session, task_id, task_input.status)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


app = create_app()
