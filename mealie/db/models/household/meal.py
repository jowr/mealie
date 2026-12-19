from typing import TYPE_CHECKING

from sqlalchemy import JSON, Float, ForeignKey, Integer, String, orm
from sqlalchemy.ext.orderinglist import ordering_list
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.orm.session import Session

from .._model_base import BaseMixins, FilterableColumn, SqlAlchemyBase
from .._model_utils.auto_init import AutoInitOptions, auto_init
from .._model_utils.guid import GUID

if TYPE_CHECKING:
    from ..group import Group
    from ..recipe import IngredientFoodModel, IngredientUnitModel, RecipeModel
    from .household import Household
    from .mealplan import GroupMealPlan
    from .shopping_list import ShoppingListMealReference


class MealItem(SqlAlchemyBase, BaseMixins):
    __tablename__ = "meal_items"

    id: FilterableColumn[GUID] = mapped_column(GUID, primary_key=True, default=GUID.generate)
    meal_id: FilterableColumn[GUID] = mapped_column(
        GUID, ForeignKey("meals.id", ondelete="CASCADE"), nullable=False, index=True
    )
    meal: Mapped[Meal] = orm.relationship("Meal", back_populates="items", foreign_keys=[meal_id])

    position: FilterableColumn[int] = mapped_column(Integer, nullable=False, default=0)
    item_type: FilterableColumn[str] = mapped_column(String, nullable=False)  # recipe, food, note or meal
    scale: FilterableColumn[float] = mapped_column(Float, nullable=False, default=1)

    # The three delete cascades below are "all, delete" without delete-orphan on purpose: an item
    # is also owned by its meal, so an item with no recipe (or food, or child meal) is not an orphan.
    recipe_id: FilterableColumn[GUID | None] = mapped_column(
        GUID, ForeignKey("recipes.id", ondelete="CASCADE"), index=True
    )
    recipe: Mapped[RecipeModel | None] = orm.relationship("RecipeModel", back_populates="meal_items")

    child_meal_id: FilterableColumn[GUID | None] = mapped_column(
        GUID, ForeignKey("meals.id", ondelete="CASCADE"), index=True
    )
    child_meal: Mapped[Meal | None] = orm.relationship(
        "Meal", back_populates="parent_items", foreign_keys=[child_meal_id]
    )

    food_id: FilterableColumn[GUID | None] = mapped_column(
        GUID, ForeignKey("ingredient_foods.id", ondelete="CASCADE"), index=True
    )
    food: Mapped[IngredientFoodModel | None] = orm.relationship("IngredientFoodModel", back_populates="meal_items")

    # a deleted unit leaves the item in place without a unit
    unit_id: FilterableColumn[GUID | None] = mapped_column(
        GUID, ForeignKey("ingredient_units.id", ondelete="SET NULL"), index=True
    )
    unit: Mapped[IngredientUnitModel | None] = orm.relationship("IngredientUnitModel", back_populates="meal_items")

    quantity: Mapped[float | None] = mapped_column(Float)
    note: Mapped[str | None] = mapped_column(String)
    changes: Mapped[list] = mapped_column(JSON, nullable=False, default=list)  # MealChange as plain JSON

    # the references are set through the id columns, never through a payload
    model_config = AutoInitOptions(exclude={"meal", "recipe", "child_meal", "food", "unit"})

    @auto_init()
    def __init__(self, **_) -> None:
        pass


class Meal(SqlAlchemyBase, BaseMixins):
    __tablename__ = "meals"

    id: FilterableColumn[GUID] = mapped_column(GUID, primary_key=True, default=GUID.generate)
    group_id: FilterableColumn[GUID] = mapped_column(GUID, ForeignKey("groups.id"), nullable=False, index=True)
    group: Mapped[Group] = orm.relationship("Group", back_populates="meals", single_parent=True)
    household_id: FilterableColumn[GUID] = mapped_column(GUID, ForeignKey("households.id"), nullable=False, index=True)
    household: Mapped[Household] = orm.relationship("Household", back_populates="meals")

    name: FilterableColumn[str] = mapped_column(String, nullable=False)
    description: Mapped[str | None] = mapped_column(String, default="")
    servings: FilterableColumn[float] = mapped_column(Float, nullable=False)  # people the meal is written for

    items: Mapped[list[MealItem]] = orm.relationship(
        "MealItem",
        back_populates="meal",
        foreign_keys=[MealItem.meal_id],
        order_by="MealItem.position",
        collection_class=ordering_list("position"),
        cascade="all, delete, delete-orphan",
    )
    # items of other meals that use this meal as a child; they go with it
    parent_items: Mapped[list[MealItem]] = orm.relationship(
        "MealItem", back_populates="child_meal", foreign_keys=[MealItem.child_meal_id], cascade="all, delete"
    )

    # Like a deleted recipe, a deleted meal takes the plan entries that use it along.
    meal_entries: Mapped[list[GroupMealPlan]] = orm.relationship(
        "GroupMealPlan", back_populates="meal", cascade="all, delete-orphan"
    )
    # No delete cascade: the reference stays on the list with meal_id set to NULL, so it can still be removed.
    shopping_list_meal_refs: Mapped[list[ShoppingListMealReference]] = orm.relationship(
        "ShoppingListMealReference", back_populates="meal"
    )

    # items are built by hand, so a payload can only reuse items that already belong to this meal
    model_config = AutoInitOptions(exclude={"items", "parent_items", "meal_entries", "shopping_list_meal_refs"})

    @auto_init()
    def __init__(self, session: Session, items: list[dict] | None = None, **_) -> None:
        if items is None:
            return

        own_items = {item.id: item for item in self.items}
        rows: list[MealItem] = []
        for data in items:
            row = own_items.get(data.get("id"))
            if row is None:
                row = MealItem(session=session, **{**data, "id": None})
            else:
                for key, value in data.items():
                    if key != "id":
                        setattr(row, key, value)
            rows.append(row)

        # rows left out are orphaned by the assignment and deleted; reorder because ordering_list
        # keeps the old position of a row that was already in the list
        self.items = rows
        self.items.reorder()
