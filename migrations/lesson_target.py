import os

from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError


URL_VARIABLE = "LESSON7_DATABASE_URL"
DATABASE = "workflow_tracker_restart_lesson7"
SOCKET_DIRECTORY = "/var/run/postgresql"
PORT = 5433
POSTGRESQL_MAJOR = 16


def lesson_database_url():
    value = os.environ.get(URL_VARIABLE)
    if not value:
        raise RuntimeError(f"{URL_VARIABLE} must be set before running migrations")

    invalid_url = (
        f"{URL_VARIABLE} must specify PostgreSQL with psycopg, database {DATABASE}, "
        f"Unix socket directory {SOCKET_DIRECTORY}, and port {PORT}, "
        "without credentials or extra options"
    )
    try:
        url = make_url(value)
    except (ArgumentError, ValueError):
        raise RuntimeError(invalid_url) from None

    socket_query = {"host": SOCKET_DIRECTORY}
    if (
        url.drivername != "postgresql+psycopg"
        or url.database != DATABASE
        or url.host is not None
        or url.username is not None
        or url.password is not None
        or not (
            (url.port == PORT and url.query == socket_query)
            or (url.port is None and url.query == {**socket_query, "port": str(PORT)})
        )
    ):
        raise RuntimeError(invalid_url)

    # libpq can fill in these options from the environment even with an explicit host.
    for name in ("PGHOSTADDR", "PGSERVICE", "PGOPTIONS"):
        if os.environ.get(name):
            raise RuntimeError(f"Unset {name} before running Lesson 7 migrations")

    return url


def verify_live_target(connection):
    database, port, version, is_unix_socket = connection.execute(text("""
        SELECT current_database(),
               current_setting('port')::integer,
               current_setting('server_version_num')::integer,
               inet_server_addr() IS NULL
    """)).one()
    if (database, port, version // 10_000, is_unix_socket) != (
        DATABASE, PORT, POSTGRESQL_MAJOR, True
    ):
        raise RuntimeError(
            f"Unexpected migration target. Expected database {DATABASE}, "
            f"port {PORT}, and PostgreSQL {POSTGRESQL_MAJOR} over a Unix socket."
        )
