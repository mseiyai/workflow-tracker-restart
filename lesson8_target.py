"""Connection allowlists for the two local Lesson 8 databases."""

import os
from dataclasses import dataclass

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError


@dataclass(frozen=True)
class DatabaseTarget:
    variable: str
    database: str


APP_TARGET = DatabaseTarget("LESSON8_APP_DATABASE_URL", "workflow_tracker_restart_lesson8_app")
TEST_TARGET = DatabaseTarget("LESSON8_TEST_DATABASE_URL", "workflow_tracker_restart_lesson8_test")
PORT = 5433
SOCKET = "/var/run/postgresql"
MAJOR = 16


def database_url(target):
    value = os.environ.get(target.variable)
    if not value:
        raise RuntimeError(f"{target.variable} must be set")

    error = (
        f"{target.variable} must use postgresql+psycopg, database {target.database}, "
        f"and socket {SOCKET} on port {PORT}, without credentials or extra options"
    )
    try:
        url = make_url(value)
    except (ArgumentError, ValueError):
        raise RuntimeError(error) from None
    if (
        url.drivername != "postgresql+psycopg"
        or url.database != target.database
        or url.host is not None
        or url.username is not None
        or url.password is not None
        or not (
            (url.port is None and url.query == {"host": SOCKET, "port": str(PORT)})
            or (url.port == PORT and url.query == {"host": SOCKET})
        )
    ):
        raise RuntimeError(error)

    for name in (
        "PGHOST", "PGHOSTADDR", "PGPORT", "PGDATABASE", "PGSERVICE",
        "PGSERVICEFILE", "PGSYSCONFDIR", "PGOPTIONS", "PGUSER",
        "PGPASSWORD", "PGPASSFILE",
    ):
        if os.environ.get(name):
            raise RuntimeError(f"Unset {name} before connecting to Lesson 8")
    return url


def verify_live_target(connection, target):
    reported = connection.execute(text("""
        SELECT pg_catalog.current_database(),
               pg_catalog.current_setting('port')::integer,
               pg_catalog.current_setting('server_version_num')::integer,
               pg_catalog.inet_server_addr() IS NULL
    """)).one()
    database, port, version, unix_socket = reported
    if (database, port, version // 10_000, unix_socket) != (
        target.database, PORT, MAJOR, True
    ):
        raise RuntimeError(
            f"Unexpected Lesson 8 target. Expected {target.database} on port {PORT}, "
            f"PostgreSQL {MAJOR}, over a Unix socket."
        )


def create_verified_engine(target):
    engine = create_engine(database_url(target))

    @event.listens_for(engine, "engine_connect")
    def check_connection(connection):
        # Verify the same connection that will execute migrations or task queries.
        try:
            verify_live_target(connection, target)
            connection.rollback()
        except BaseException:
            connection.close()
            raise

    return engine
