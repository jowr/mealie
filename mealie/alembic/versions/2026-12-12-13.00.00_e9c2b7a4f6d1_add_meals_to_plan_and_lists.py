"""add meals to plan and lists

Revision ID: e9c2b7a4f6d1
Revises: d7a41c8e5f02
Create Date: 2026-12-12 13:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

import mealie.db.migration_types

# revision identifiers, used by Alembic.
revision = "e9c2b7a4f6d1"
down_revision: str | None = "d7a41c8e5f02"
branch_labels: str | tuple[str, ...] | None = None
depends_on: str | tuple[str, ...] | None = None


def upgrade():
    with op.batch_alter_table("group_meal_plans", schema=None) as batch_op:
        batch_op.add_column(sa.Column("meal_id", mealie.db.migration_types.GUID(), nullable=True))
        batch_op.add_column(sa.Column("meal_servings", sa.Float(), nullable=True))
        batch_op.create_index(batch_op.f("ix_group_meal_plans_meal_id"), ["meal_id"], unique=False)
        batch_op.create_foreign_key(
            "fk_group_meal_plans_meal_id_meals", "meals", ["meal_id"], ["id"], ondelete="CASCADE"
        )

    op.create_table(
        "shopping_list_meal_references",
        sa.Column("id", mealie.db.migration_types.GUID(), nullable=False),
        sa.Column("shopping_list_id", mealie.db.migration_types.GUID(), nullable=False),
        sa.Column("meal_id", mealie.db.migration_types.GUID(), nullable=True),
        sa.Column("meal_name", sa.String(), nullable=False),
        sa.Column("servings", sa.Float(), nullable=False),
        sa.Column("contributions", sa.JSON(), nullable=False),
        sa.Column("created_at", mealie.db.migration_types.NaiveDateTime(), nullable=True),
        sa.Column("update_at", mealie.db.migration_types.NaiveDateTime(), nullable=True),
        sa.ForeignKeyConstraint(["meal_id"], ["meals.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["shopping_list_id"], ["shopping_lists.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("shopping_list_meal_references", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_shopping_list_meal_references_created_at"), ["created_at"], unique=False)
        batch_op.create_index(batch_op.f("ix_shopping_list_meal_references_meal_id"), ["meal_id"], unique=False)
        batch_op.create_index(
            batch_op.f("ix_shopping_list_meal_references_shopping_list_id"), ["shopping_list_id"], unique=False
        )


def downgrade():
    with op.batch_alter_table("shopping_list_meal_references", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_shopping_list_meal_references_shopping_list_id"))
        batch_op.drop_index(batch_op.f("ix_shopping_list_meal_references_meal_id"))
        batch_op.drop_index(batch_op.f("ix_shopping_list_meal_references_created_at"))

    op.drop_table("shopping_list_meal_references")

    # an entry that only holds a meal would be left with no recipe, no meal and no title, which is not a valid entry
    op.execute(sa.text("DELETE FROM group_meal_plans WHERE meal_id IS NOT NULL"))

    with op.batch_alter_table("group_meal_plans", schema=None) as batch_op:
        batch_op.drop_constraint("fk_group_meal_plans_meal_id_meals", type_="foreignkey")
        batch_op.drop_index(batch_op.f("ix_group_meal_plans_meal_id"))
        batch_op.drop_column("meal_servings")
        batch_op.drop_column("meal_id")
