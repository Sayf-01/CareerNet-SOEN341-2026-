"""add saved_searches and notification job_id

Revision ID: a7c3e9d41b26
Revises: 1dae1f3df735
Create Date: 2026-11-30 22:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a7c3e9d41b26'
down_revision: Union[str, Sequence[str], None] = '1dae1f3df735'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # New table for saved job searches
    op.create_table(
        "saved_searches",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("keyword", sa.String(length=100), nullable=True),
        sa.Column("location", sa.String(length=100), nullable=True),
        sa.Column("category", sa.String(length=100), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_saved_searches_user_id"), "saved_searches", ["user_id"], unique=False)

    # The job a notification is about (for job alerts); emptied if the job is deleted
    # batch mode so it also works on SQLite, which can't add a foreign key with ALTER
    with op.batch_alter_table("notifications") as batch_op:
        batch_op.add_column(sa.Column("job_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            "fk_notifications_job_id_jobs", "jobs", ["job_id"], ["id"], ondelete="SET NULL"
        )


def downgrade() -> None:
    # Undo in reverse order
    with op.batch_alter_table("notifications") as batch_op:
        batch_op.drop_constraint("fk_notifications_job_id_jobs", type_="foreignkey")
        batch_op.drop_column("job_id")
    op.drop_index(op.f("ix_saved_searches_user_id"), table_name="saved_searches")
    op.drop_table("saved_searches")
