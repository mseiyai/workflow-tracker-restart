FROM python:3.10-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && useradd --uid 10001 --no-create-home app

COPY api.py compose_target.py database.py lesson8_target.py models.py task_repository.py task_summary.py alembic-compose.ini ./
COPY migrations/versions/ migrations/versions/
COPY migrations_compose/ migrations_compose/

USER app
CMD ["python", "-m", "uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8001"]
