"""Apply the reviewed revisions to the verified Compose database."""

from alembic import context

from compose_target import create_compose_engine
from models import Base


def run_migrations():
    if context.is_offline_mode():
        raise RuntimeError("Compose migrations require live target verification")

    engine = create_compose_engine()
    try:
        with engine.connect() as connection:
            context.configure(connection=connection, target_metadata=Base.metadata)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


run_migrations()
