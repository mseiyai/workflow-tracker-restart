"""Database target shared by the Compose API and migration job."""

import os

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import URL


DATABASE = "workflow_tracker_restart_lesson9"
PORT = 5432
MAJOR = 16


def compose_database_url():
    for name in sorted(os.environ):
        if os.environ[name] and (name.startswith("PG") or name == "DATABASE_URL"):
            raise RuntimeError(f"Unset {name} before connecting to the Compose database")

    for name in ("POSTGRES_USER", "POSTGRES_PASSWORD"):
        if not os.environ.get(name):
            raise RuntimeError(f"{name} must be set for the Compose database")

    return URL.create(
        "postgresql+psycopg",
        username=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        host="db",
        port=PORT,
        database=DATABASE,
    )


def verify_compose_target(connection):
    database, port, version, tcp = connection.execute(text("""
        SELECT pg_catalog.current_database(),
               pg_catalog.current_setting('port')::integer,
               pg_catalog.current_setting('server_version_num')::integer,
               pg_catalog.inet_server_addr() IS NOT NULL
    """)).one()
    if (database, port, version // 10_000, tcp) != (DATABASE, PORT, MAJOR, True):
        raise RuntimeError(
            f"Unexpected Compose target. Expected {DATABASE} on port {PORT}, "
            f"PostgreSQL {MAJOR}, over TCP."
        )


def create_compose_engine():
    engine = create_engine(compose_database_url(), pool_pre_ping=True)

    @event.listens_for(engine, "engine_connect")
    def check_connection(connection):
        try:
            verify_compose_target(connection)
            connection.rollback()
        except BaseException:
            connection.close()
            raise

    return engine
