import datetime
from enum import StrEnum
from typing import Annotated, ClassVar, Self

from pydantic import UUID4, ConfigDict, Field, StringConstraints, model_validator
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.interfaces import LoaderOption

from mealie.db.models.household.meal import Meal, MealItem
from mealie.schema._mealie import MealieModel
from mealie.schema._mealie.mealie_model import MealieOutModel, UpdatedAtField
from mealie.schema.recipe.recipe import RecipeSummary
from mealie.schema.recipe.recipe_ingredient import IngredientFoodOut, IngredientUnitOut, RecipeIngredient
from mealie.schema.response.pagination import PaginationBase


class MealItemType(StrEnum):
    recipe = "recipe"
    food = "food"
    note = "note"
    meal = "meal"


class MealItemCreate(MealieModel):
    id: UUID4 | None = None
    item_type: MealItemType
    scale: float = Field(1, gt=0)
    recipe_id: UUID4 | None = None
    child_meal_id: UUID4 | None = None
    food_id: UUID4 | None = None
    unit_id: UUID4 | None = None
    quantity: float | None = Field(None, ge=0)
    note: str | None = None

    @model_validator(mode="after")
    def check_item_type(self) -> Self:
        """Require the fields of the item type and clear the others."""
        match self.item_type:
            case MealItemType.recipe:
                if self.recipe_id is None:
                    raise ValueError("a recipe item needs recipe_id")
            case MealItemType.meal:
                if self.child_meal_id is None:
                    raise ValueError("a meal item needs child_meal_id")
            case MealItemType.food:
                if self.food_id is None:
                    raise ValueError("a food item needs food_id")
                if self.quantity is None:
                    self.quantity = 1
            case MealItemType.note:
                if not (self.note and self.note.strip()):
                    raise ValueError("a note item needs a note")

        if self.item_type != MealItemType.recipe:
            self.recipe_id = None
        if self.item_type != MealItemType.meal:
            self.child_meal_id = None
        if self.item_type != MealItemType.food:
            self.food_id = self.unit_id = self.quantity = None
        if self.item_type == MealItemType.meal:
            self.note = None
        return self


class MealSummary(MealieOutModel):
    id: UUID4
    name: str
    description: str = ""
    servings: float
    model_config = ConfigDict(from_attributes=True)

    _searchable_properties: ClassVar[list[str]] = ["name"]


class MealItemOut(MealItemCreate, MealieOutModel):
    id: UUID4
    position: int
    recipe: RecipeSummary | None = None
    food: IngredientFoodOut | None = None
    unit: IngredientUnitOut | None = None
    child_meal: MealSummary | None = None
    model_config = ConfigDict(from_attributes=True)

    @classmethod
    def loader_options(cls) -> list[LoaderOption]:
        return [
            selectinload(MealItem.recipe).options(*RecipeSummary.loader_options()),
            selectinload(MealItem.food).options(*IngredientFoodOut.loader_options()),
            selectinload(MealItem.unit).options(*IngredientUnitOut.loader_options()),
            selectinload(MealItem.child_meal),
        ]


class MealCreate(MealieModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    description: str = ""
    servings: float = Field(4, gt=0)
    items: list[MealItemCreate] = []

    @model_validator(mode="after")
    def check_item_ids_are_unique(self) -> Self:
        """Reject the same item id twice, which would silently merge two entries."""
        ids = [item.id for item in self.items if item.id]
        if len(ids) != len(set(ids)):
            raise ValueError("an item id may only be used once")
        return self


class MealUpdate(MealCreate):
    pass


class MealSave(MealCreate):
    group_id: UUID4
    household_id: UUID4


class MealOut(MealSummary):
    group_id: UUID4
    household_id: UUID4
    items: list[MealItemOut] = []
    created_at: datetime.datetime | None = None
    updated_at: datetime.datetime | None = UpdatedAtField(None)

    @classmethod
    def loader_options(cls) -> list[LoaderOption]:
        return [selectinload(Meal.items).options(*MealItemOut.loader_options())]


class MealPagination(PaginationBase):
    items: list[MealOut]


class MealExpandedRecipe(MealieOutModel):
    meal_item_id: UUID4
    recipe: RecipeSummary
    scale: float
    ingredients: list[RecipeIngredient]
    """The recipe's own ingredients, unscaled"""


class MealExpandedFood(MealieOutModel):
    meal_item_id: UUID4
    food: IngredientFoodOut
    unit: IngredientUnitOut | None = None
    quantity: float
    """Already scaled to the requested servings"""
    note: str | None = None


class MealExpanded(MealieOutModel):
    meal: MealSummary
    servings: float
    recipes: list[MealExpandedRecipe] = []
    foods: list[MealExpandedFood] = []
    notes: list[str] = []
