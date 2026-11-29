from alembic import context
from sqlalchemy import create_engine, pool

from migrations.lesson_target import lesson_database_url, verify_live_target
from models import Base


target_metadata = Base.metadata


def run_migrations_offline():
    context.configure(
        url=lesson_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    connectable = create_engine(
        lesson_database_url(),
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        verify_live_target(connection)
        # End the transaction opened by the read-only check before Alembic starts its own.
        connection.rollback()
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
