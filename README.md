# Workflow Tracker Restart

A learning project for a small stationery business.

The planned application will help the owner track work, such as preparing a
school stationery quotation. A task can be pending, in progress, or done.

This project uses synthetic example data only.

## First planned workflow

Prepare a stationery quotation for a fictional school.

1. **Pending** — Record the request for 50 exercise books and 25 pencils.
2. **In progress** — Check the example prices and draft the quotation.
3. **Done** — Review the quotation and mark the task complete.

## Lesson 8 local setup

The API stores tasks in PostgreSQL. The application and integration tests use
different, pre-created databases on PostgreSQL 16 at the local socket on port
5433. The application starts with an empty task list on a fresh database.

```sh
export LESSON8_APP_DATABASE_URL='postgresql+psycopg:///workflow_tracker_restart_lesson8_app?host=/var/run/postgresql&port=5433'
export LESSON8_TEST_DATABASE_URL='postgresql+psycopg:///workflow_tracker_restart_lesson8_test?host=/var/run/postgresql&port=5433'

.venv/bin/python -m alembic -c alembic-lesson8.ini -x target=app current
.venv/bin/python -m alembic -c alembic-lesson8.ini -x target=test current
.venv/bin/python -m alembic -c alembic-lesson8.ini -x target=app upgrade head
.venv/bin/python -m alembic -c alembic-lesson8.ini -x target=test upgrade head
```

The Lesson 8 config uses the existing revision files. Its migration
environment verifies the chosen database on the live connection before Alembic
can run. The original `alembic.ini` remains the Lesson 7 entry point.

Run the backend tests with `.venv/bin/python -m unittest discover -v` after
exporting the test URL. Run one integration suite at a time against an empty
test tasks table. The suite uses synthetic titles unique to each test and
deletes only its own records. Discovery skips the PostgreSQL tests when the
test variable is absent. To require the integration tests, run
`.venv/bin/python test_api.py -v`.

Start the API with `.venv/bin/python -m uvicorn api:app --port 8001` and run
`npm --prefix frontend run dev` in a separate terminal. The Vite development
server proxies API requests to port 8001.
