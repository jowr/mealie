"""add meals

Revision ID: d7a41c8e5f02
Revises: b3e8f1a6c924
Create Date: 2026-12-12 12:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

import mealie.db.migration_types

# revision identifiers, used by Alembic.
revision = "d7a41c8e5f02"
down_revision: str | None = "b3e8f1a6c924"
branch_labels: str | tuple[str, ...] | None = None
depends_on: str | tuple[str, ...] | None = None


def upgrade():
    op.create_table(
        "meals",
        sa.Column("id", mealie.db.migration_types.GUID(), nullable=False),
        sa.Column("group_id", mealie.db.migration_types.GUID(), nullable=False),
        sa.Column("household_id", mealie.db.migration_types.GUID(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("description", sa.String(), nullable=True),
        sa.Column("servings", sa.Float(), nullable=False),
        sa.Column("created_at", mealie.db.migration_types.NaiveDateTime(), nullable=True),
        sa.Column("update_at", mealie.db.migration_types.NaiveDateTime(), nullable=True),
        sa.ForeignKeyConstraint(["group_id"], ["groups.id"]),
        sa.ForeignKeyConstraint(["household_id"], ["households.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("meals", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_meals_created_at"), ["created_at"], unique=False)
        batch_op.create_index(batch_op.f("ix_meals_group_id"), ["group_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_meals_household_id"), ["household_id"], unique=False)

    op.create_table(
        "meal_items",
        sa.Column("id", mealie.db.migration_types.GUID(), nullable=False),
        sa.Column("meal_id", mealie.db.migration_types.GUID(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("item_type", sa.String(), nullable=False),
        sa.Column("scale", sa.Float(), nullable=False),
        sa.Column("recipe_id", mealie.db.migration_types.GUID(), nullable=True),
        sa.Column("child_meal_id", mealie.db.migration_types.GUID(), nullable=True),
        sa.Column("food_id", mealie.db.migration_types.GUID(), nullable=True),
        sa.Column("unit_id", mealie.db.migration_types.GUID(), nullable=True),
        sa.Column("quantity", sa.Float(), nullable=True),
        sa.Column("note", sa.String(), nullable=True),
        sa.Column("created_at", mealie.db.migration_types.NaiveDateTime(), nullable=True),
        sa.Column("update_at", mealie.db.migration_types.NaiveDateTime(), nullable=True),
        sa.ForeignKeyConstraint(["child_meal_id"], ["meals.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["food_id"], ["ingredient_foods.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["meal_id"], ["meals.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["recipe_id"], ["recipes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["unit_id"], ["ingredient_units.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("meal_items", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_meal_items_child_meal_id"), ["child_meal_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_meal_items_created_at"), ["created_at"], unique=False)
        batch_op.create_index(batch_op.f("ix_meal_items_food_id"), ["food_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_meal_items_meal_id"), ["meal_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_meal_items_recipe_id"), ["recipe_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_meal_items_unit_id"), ["unit_id"], unique=False)


def downgrade():
    with op.batch_alter_table("meal_items", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_meal_items_unit_id"))
        batch_op.drop_index(batch_op.f("ix_meal_items_recipe_id"))
        batch_op.drop_index(batch_op.f("ix_meal_items_meal_id"))
        batch_op.drop_index(batch_op.f("ix_meal_items_food_id"))
        batch_op.drop_index(batch_op.f("ix_meal_items_created_at"))
        batch_op.drop_index(batch_op.f("ix_meal_items_child_meal_id"))

    op.drop_table("meal_items")

    with op.batch_alter_table("meals", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_meals_household_id"))
        batch_op.drop_index(batch_op.f("ix_meals_group_id"))
        batch_op.drop_index(batch_op.f("ix_meals_created_at"))

    op.drop_table("meals")
