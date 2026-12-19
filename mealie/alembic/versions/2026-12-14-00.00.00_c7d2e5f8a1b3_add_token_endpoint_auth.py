"""add token endpoint auth method and external id to users

Revision ID: c7d2e5f8a1b3
Revises: a5f3c9d2b8e1
Create Date: 2026-12-14 00:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "c7d2e5f8a1b3"
down_revision: str | None = "a5f3c9d2b8e1"
branch_labels: str | tuple[str, ...] | None = None
depends_on: str | tuple[str, ...] | None = None


def is_postgres():
    return op.get_context().dialect.name == "postgresql"


def upgrade():
    # PostgreSQL keeps the auth methods as a database enum; SQLite stores them as plain text
    if is_postgres():
        op.execute("ALTER TYPE authmethod ADD VALUE IF NOT EXISTS 'TOKEN_ENDPOINT'")

    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.add_column(sa.Column("external_id", sa.String(), nullable=True))
        batch_op.create_index(batch_op.f("ix_users_external_id"), ["external_id"], unique=True)


def downgrade():
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_users_external_id"))
        batch_op.drop_column("external_id")
