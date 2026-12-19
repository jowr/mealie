"""add food unit conversions

Revision ID: 5c7d2e91a4b3
Revises: a136609cde0f
Create Date: 2026-12-12 09:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

import mealie.db.migration_types

# revision identifiers, used by Alembic.
revision = "5c7d2e91a4b3"
down_revision: str | None = "a136609cde0f"
branch_labels: str | tuple[str, ...] | None = None
depends_on: str | tuple[str, ...] | None = None


def upgrade():
    op.create_table(
        "ingredient_food_unit_conversions",
        sa.Column("id", mealie.db.migration_types.GUID(), nullable=False),
        sa.Column("group_id", mealie.db.migration_types.GUID(), nullable=False),
        sa.Column("food_id", mealie.db.migration_types.GUID(), nullable=False),
        sa.Column("unit_id", mealie.db.migration_types.GUID(), nullable=False),
        sa.Column("standard_quantity", sa.Float(), nullable=False),
        sa.Column("standard_unit", sa.String(), nullable=False),
        sa.Column("created_at", mealie.db.migration_types.NaiveDateTime(), nullable=True),
        sa.Column("update_at", mealie.db.migration_types.NaiveDateTime(), nullable=True),
        sa.ForeignKeyConstraint(["food_id"], ["ingredient_foods.id"]),
        sa.ForeignKeyConstraint(["group_id"], ["groups.id"]),
        sa.ForeignKeyConstraint(["unit_id"], ["ingredient_units.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("food_id", "unit_id", name="ingredient_food_unit_conversions_food_id_unit_id_key"),
    )
    with op.batch_alter_table("ingredient_food_unit_conversions", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_ingredient_food_unit_conversions_created_at"), ["created_at"], unique=False
        )
        batch_op.create_index(batch_op.f("ix_ingredient_food_unit_conversions_food_id"), ["food_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_ingredient_food_unit_conversions_group_id"), ["group_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_ingredient_food_unit_conversions_unit_id"), ["unit_id"], unique=False)


def downgrade():
    with op.batch_alter_table("ingredient_food_unit_conversions", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_ingredient_food_unit_conversions_unit_id"))
        batch_op.drop_index(batch_op.f("ix_ingredient_food_unit_conversions_group_id"))
        batch_op.drop_index(batch_op.f("ix_ingredient_food_unit_conversions_food_id"))
        batch_op.drop_index(batch_op.f("ix_ingredient_food_unit_conversions_created_at"))

    op.drop_table("ingredient_food_unit_conversions")
