"""add meal changes

Revision ID: a5f3c9d2b8e1
Revises: e9c2b7a4f6d1
Create Date: 2026-12-12 14:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "a5f3c9d2b8e1"
down_revision: str | None = "e9c2b7a4f6d1"
branch_labels: str | tuple[str, ...] | None = None
depends_on: str | tuple[str, ...] | None = None


def upgrade():
    with op.batch_alter_table("meal_items", schema=None) as batch_op:
        # the server default makes existing rows valid; the model default covers new rows
        batch_op.add_column(sa.Column("changes", sa.JSON(), nullable=False, server_default="[]"))

    with op.batch_alter_table("group_meal_plans", schema=None) as batch_op:
        batch_op.add_column(sa.Column("meal_changes", sa.JSON(), nullable=True))


def downgrade():
    with op.batch_alter_table("group_meal_plans", schema=None) as batch_op:
        batch_op.drop_column("meal_changes")

    with op.batch_alter_table("meal_items", schema=None) as batch_op:
        batch_op.drop_column("changes")
