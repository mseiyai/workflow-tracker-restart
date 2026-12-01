"""Fail-closed connection guard for the disposable GitHub Actions database."""

import os
from dataclasses import dataclass

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import URL


@dataclass(frozen=True)
class DatabaseTarget:
    variable: str
    database: str


CI_TARGET = DatabaseTarget("GITHUB_ACTIONS", "workflow_tracker_restart_ci")
USER = "workflow_tracker_ci"
PASSWORD = "synthetic-ci-only-password"
HOST = "127.0.0.1"
PORT = 5432
MAJOR = 16


def ci_database_url():
    if os.environ.get("GITHUB_ACTIONS") != "true" or os.environ.get("CI") != "true":
        raise RuntimeError("The CI database target is available only in GitHub Actions")
    if os.environ.get("WORKFLOW_TRACKER_TEST_TARGET") != "ci":
        raise RuntimeError("WORKFLOW_TRACKER_TEST_TARGET must be ci")

    for name in sorted(os.environ):
        if os.environ[name] and (name.startswith("PG") or name == "DATABASE_URL"):
            raise RuntimeError(f"Unset {name} before connecting to the CI database")

    return URL.create(
        "postgresql+psycopg",
        username=USER,
        password=PASSWORD,
        host=HOST,
        port=PORT,
        database=CI_TARGET.database,
    )


def verify_ci_target(connection):
    reported = connection.execute(text("""
        SELECT pg_catalog.current_database(),
               current_user,
               pg_catalog.current_setting('port')::integer,
               pg_catalog.current_setting('server_version_num')::integer,
               pg_catalog.inet_server_addr() = inet '127.0.0.1'
    """)).one()
    expected = (CI_TARGET.database, USER, PORT, MAJOR, True)
    database, user, port, version, loopback = reported
    if (database, user, port, version // 10_000, loopback) != expected:
        raise RuntimeError(
            f"Unexpected CI target. Expected {CI_TARGET.database} as {USER} on "
            f"127.0.0.1:{PORT}, PostgreSQL {MAJOR}."
        )


def create_ci_engine():
    engine = create_engine(ci_database_url(), pool_pre_ping=True)

    @event.listens_for(engine, "engine_connect")
    def check_connection(connection):
        try:
            verify_ci_target(connection)
            connection.rollback()
        except BaseException:
            connection.close()
            raise

    return engine
