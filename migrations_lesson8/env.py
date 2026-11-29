"""Run the reviewed revisions against one explicitly selected Lesson 8 target."""

from alembic import context

from lesson8_target import APP_TARGET, TEST_TARGET, create_verified_engine
from models import Base


def run_migrations():
    arguments = context.get_x_argument()
    if arguments == ["target=app"]:
        target = APP_TARGET
    elif arguments == ["target=test"]:
        target = TEST_TARGET
    else:
        raise RuntimeError("Specify exactly one of -x target=app or -x target=test")
    if context.is_offline_mode():
        raise RuntimeError("Lesson 8 migrations require live target verification")

    engine = create_verified_engine(target)
    try:
        with engine.connect() as connection:
            context.configure(connection=connection, target_metadata=Base.metadata)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


run_migrations()
