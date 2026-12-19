from pydantic import UUID4, ConfigDict, Field

from mealie.schema._mealie import MealieModel
from mealie.schema._mealie.mealie_model import MealieOutModel
from mealie.schema.recipe.recipe_ingredient import StandardizedUnitType
from mealie.schema.response.pagination import PaginationBase


class FoodUnitConversionCreate(MealieModel):
    food_id: UUID4
    unit_id: UUID4 | None = None
    """None means one piece of the food, as in '2 onions'"""
    standard_quantity: float = Field(gt=0)
    standard_unit: StandardizedUnitType


class FoodUnitConversionSave(FoodUnitConversionCreate):
    group_id: UUID4


class FoodUnitConversionOut(FoodUnitConversionSave, MealieOutModel):
    id: UUID4
    model_config = ConfigDict(from_attributes=True)


class FoodUnitConversionPagination(PaginationBase):
    items: list[FoodUnitConversionOut]
