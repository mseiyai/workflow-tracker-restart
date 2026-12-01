"""Task queries and write transactions, independent of HTTP."""

from sqlalchemy import func, select, update

from models import Task
from task_summary import STATUSES


def list_tasks(session, status=None):
    query = select(Task).order_by(Task.id)
    if status is not None:
        query = query.where(Task.status == status)
    return session.scalars(query).all()


def get_task(session, task_id):
    return session.get(Task, task_id)


def status_counts(session):
    counts = dict(session.execute(
        select(Task.status, func.count()).group_by(Task.status)
    ).all())
    return {status: counts.get(status, 0) for status in STATUSES}


def create_task(session, title):
    with session.begin():
        task = Task(title=title, status="pending")
        session.add(task)
    return task


def update_status(session, task_id, status):
    with session.begin():
        task = session.scalars(
            update(Task).where(Task.id == task_id).values(status=status).returning(Task)
        ).one_or_none()
    return task
