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

## Lesson 9 with Docker Compose

Install Docker Engine and Docker Compose, then run these commands from the
repository root. Compose runs its own PostgreSQL 16 database and stores its
data in a named Docker volume. Use synthetic data only.

Create a local `.env` file in your editor. Set `POSTGRES_USER` to a new
database username and `POSTGRES_PASSWORD` to a strong, unique password, one
`NAME=value` entry per line. Single-quote the password value if it contains
`$` so Compose treats it literally. Git and the Docker build ignore `.env`.
Keep the file private and use `docker compose config --quiet` to validate the
configuration without printing resolved credentials.

```sh
docker compose config --quiet
docker compose build api
docker compose up -d --no-build
docker compose ps -a
```

`Dockerfile` builds the existing backend with `python:3.10-slim` and runs
it as a non-root user. Both backend services use the same image.
`compose.yaml` starts `db` from `postgres:16`, waits for its TCP readiness
check, then runs `migrate`. The migration job uses `alembic-compose.ini`
and applies the existing revisions after verifying the database connection.
The API starts only after the job exits successfully. In `docker compose
ps -a`, look for a healthy `db`, an exited `migrate` with code 0, and a
running `api`. If migration fails, check `docker compose logs migrate`
locally and resolve the cause before starting the API.

Open <http://127.0.0.1:8001/docs> and try `GET /tasks` and `GET /summary`.
The tasks endpoint returns an empty list on a fresh volume. If 8001 is
already in use, set `WORKFLOW_TRACKER_API_PORT=18001` in `.env` and use
<http://127.0.0.1:18001/docs>. Only the API is published to the host.

```sh
docker compose stop
```

Use `docker compose up -d --no-build` to start again. To remove the
containers and network while keeping the data, use `docker compose down`
without `--volumes`. Avoid volume removal or pruning. PostgreSQL applies
the initial username and password when it initializes an empty volume.
Editing `.env` later does not change credentials stored in the database.

## Lesson 10 pull-request checks

The repository includes `.github/workflows/ci.yml`. It runs for pull requests
whose base branch is `main` and checks out the pull request's current head
commit. It requests only read access to repository contents and neither uses
production secrets nor publishes the Docker image.

Use a new GitHub repository named `workflow-tracker-restart`; do not rename,
replace, or reuse `mseiyai/workflow-tracker`. Creating that repository,
configuring this checkout's remote, pushing the feature branch, and opening a
pull request are deliberate external steps and are not performed by the local
setup.

After the first pull request run, protect `main` in the restart repository and
require these four status checks:

- `Backend unit tests`
- `PostgreSQL integration`
- `Frontend checks`
- `API image build`

The integration job starts a fresh PostgreSQL 16 container with Docker host
networking and binds PostgreSQL only to the Linux runner's `127.0.0.1:5432`.
That lets PostgreSQL see the loopback address itself. A published Docker port
would make it see the container's bridge address instead. The job checks that
the port is free before startup and removes the container when the step exits.
Its fixed credentials are synthetic and useful only on the runner. A
separate fail-closed guard verifies GitHub Actions mode, the database name,
role, port, server version, and TCP loopback connection before migrations or
tests can use it. The job applies the reviewed revisions, checks that Alembic
reached every migration head, and then invokes `test_api.py` directly. That
direct invocation fails in CI if the target is unavailable, any integration
test is skipped, or zero integration tests run.

Before merging, open the pull request's **Checks** tab after the latest push.
Confirm all four required checks passed and that each run shows the same head
commit SHA as the newest commit displayed on the pull request. An older green
run does not review a newer commit. Merge only after the reviewer explicitly
chooses to merge; this project does not enable an automatic merge step.

GitHub-hosted runner use is free for public repositories on standard runners.
Private repositories consume the account's included Actions minutes and then
may incur charges or stop running, depending on the account's spending limit.
The PostgreSQL service and Docker build run inside those same billed runner
minutes; they do not require a separately hosted database.
