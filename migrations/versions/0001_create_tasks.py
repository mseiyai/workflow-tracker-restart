"""Create the tasks table."""

from alembic import op
import sqlalchemy as sa


revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "tasks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.CheckConstraint(
            "length(btrim(title)) > 0",
            name="ck_tasks_title_not_blank",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'in_progress', 'done')",
            name="ck_tasks_status",
        ),
    )


def downgrade():
    op.drop_table("tasks")
