"""Reject task titles made entirely of ASCII spaces, tabs, CRs, or LFs."""

from alembic import op


revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint("ck_tasks_title_not_blank", "tasks", type_="check")
    op.create_check_constraint(
        "ck_tasks_title_not_blank",
        "tasks",
        "length(btrim(title, ' ' || chr(9) || chr(13) || chr(10))) > 0",
    )


def downgrade():
    op.drop_constraint("ck_tasks_title_not_blank", "tasks", type_="check")
    op.create_check_constraint(
        "ck_tasks_title_not_blank",
        "tasks",
        "length(btrim(title)) > 0",
    )
