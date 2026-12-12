"""add shopping unit and piece conversions

Revision ID: b3e8f1a6c924
Revises: 5c7d2e91a4b3
Create Date: 2026-12-12 11:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

import mealie.db.migration_types

# revision identifiers, used by Alembic.
revision = "b3e8f1a6c924"
down_revision: str | None = "5c7d2e91a4b3"
branch_labels: str | tuple[str, ...] | None = None
depends_on: str | tuple[str, ...] | None = None


def upgrade():
    # a NULL unit means one piece of the food; SQLite needs batch mode to change a column
    with op.batch_alter_table("ingredient_food_unit_conversions", schema=None) as batch_op:
        batch_op.alter_column("unit_id", existing_type=mealie.db.migration_types.GUID(), nullable=True)

    # a named foreign key is needed so batch mode can drop it again on SQLite
    with op.batch_alter_table("ingredient_foods", schema=None) as batch_op:
        batch_op.add_column(sa.Column("shopping_unit_id", mealie.db.migration_types.GUID(), nullable=True))
        batch_op.create_index(batch_op.f("ix_ingredient_foods_shopping_unit_id"), ["shopping_unit_id"], unique=False)
        batch_op.create_foreign_key(
            "fk_ingredient_foods_shopping_unit_id",
            "ingredient_units",
            ["shopping_unit_id"],
            ["id"],
            ondelete="SET NULL",
        )

    # the unique constraint ignores a NULL unit_id, so one piece conversion per food needs its own index
    op.create_index(
        "ix_ingredient_food_unit_conversions_piece",
        "ingredient_food_unit_conversions",
        ["food_id"],
        unique=True,
        sqlite_where=sa.text("unit_id IS NULL"),
        postgresql_where=sa.text("unit_id IS NULL"),
    )


def downgrade():
    # rows without a unit cannot exist once unit_id is NOT NULL again
    op.drop_index("ix_ingredient_food_unit_conversions_piece", table_name="ingredient_food_unit_conversions")
    op.execute(sa.text("DELETE FROM ingredient_food_unit_conversions WHERE unit_id IS NULL"))

    with op.batch_alter_table("ingredient_foods", schema=None) as batch_op:
        batch_op.drop_constraint("fk_ingredient_foods_shopping_unit_id", type_="foreignkey")
        batch_op.drop_index(batch_op.f("ix_ingredient_foods_shopping_unit_id"))
        batch_op.drop_column("shopping_unit_id")

    with op.batch_alter_table("ingredient_food_unit_conversions", schema=None) as batch_op:
        batch_op.alter_column("unit_id", existing_type=mealie.db.migration_types.GUID(), nullable=False)
