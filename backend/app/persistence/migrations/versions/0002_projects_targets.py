"""Progetti e target autorizzati.

Revision ID: 0002
Revises: 0001
"""

from datetime import datetime

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def _timestamp(name: str) -> sa.Column[datetime]:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def upgrade() -> None:
    op.create_table(
        "projects",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.String(2000), nullable=False),
        _timestamp("created_at"),
        _timestamp("updated_at"),
        sa.PrimaryKeyConstraint("id", name="pk_projects"),
    )
    op.create_table(
        "targets",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("origin", sa.String(300), nullable=False),
        sa.Column("start_url", sa.String(2000), nullable=False),
        sa.Column("authorization_note", sa.String(500), nullable=False),
        sa.Column("private_exception", sa.Boolean(), nullable=False),
        _timestamp("created_at"),
        sa.PrimaryKeyConstraint("id", name="pk_targets"),
        sa.ForeignKeyConstraint(
            ["project_id"], ["projects.id"], name="fk_targets_project_id", ondelete="CASCADE"
        ),
        sa.UniqueConstraint("project_id", "origin", name="uq_targets_project_id"),
    )


def downgrade() -> None:
    op.drop_table("targets")
    op.drop_table("projects")
