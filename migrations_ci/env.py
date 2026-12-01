"""Apply the reviewed revisions only to the verified disposable CI database."""

from alembic import context

from ci_target import create_ci_engine
from models import Base


def run_migrations():
    if context.is_offline_mode():
        raise RuntimeError("CI migrations require live target verification")

    engine = create_ci_engine()
    try:
        with engine.connect() as connection:
            context.configure(connection=connection, target_metadata=Base.metadata)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


run_migrations()
