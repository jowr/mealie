import datetime
from datetime import date, timedelta
from enum import StrEnum
from typing import Annotated, Self
from uuid import UUID

from pydantic import (
    UUID4,
    ConfigDict,
    Field,
    FieldSerializationInfo,
    field_serializer,
    field_validator,
    model_validator,
)
from pydantic_core.core_schema import ValidationInfo
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.interfaces import LoaderOption

from mealie.db.models.household import GroupMealPlan
from mealie.db.models.users.users import User
from mealie.schema._mealie import MealieModel
from mealie.schema._mealie.mealie_model import MealieOutModel, UpdatedAtField
from mealie.schema.household.meal import MealChange, MealSummary, dump_changes
from mealie.schema.recipe.recipe import RecipeSummary
from mealie.schema.response.pagination import PaginationBase


class PlanEntryType(StrEnum):
    breakfast = "breakfast"
    lunch = "lunch"
    dinner = "dinner"
    side = "side"
    snack = "snack"
    drink = "drink"
    dessert = "dessert"


WEEK_ENTRY_LENGTH = timedelta(days=6)
"""How far `end_date` is from `date` on an entry planned for a week instead of a specific day"""


def validate_end_date(value: date | None, info: ValidationInfo) -> date | None:
    """Only single-day entries (no `end_date`) and week entries are supported"""
    start = info.data.get("date")
    if value is not None and start is not None and value != start + WEEK_ENTRY_LENGTH:
        raise ValueError(f"`end_date` must be empty or {WEEK_ENTRY_LENGTH.days} days after `date`")

    return value


class RandomPlanEntryCreate(MealieModel):
    date: date
    end_date: datetime.date | None = None
    entry_type: PlanEntryType = PlanEntryType.dinner

    _validate_end_date = field_validator("end_date")(validate_end_date)


class PlanEntryReorderUpdate(MealieModel):
    date: date
    end_date: datetime.date | None = None
    entry_ids: list[int]

    _validate_end_date = field_validator("end_date")(validate_end_date)


class PlanEntryCreate(MealieModel):
    date: date
    end_date: datetime.date | None = None
    entry_type: PlanEntryType = PlanEntryType.breakfast
    title: str = ""
    text: str = ""
    recipe_id: UUID | None = None
    recipe_scale: Annotated[float, Field(gt=0)] = 1.0
    meal_id: UUID4 | None = None
    meal_servings: float | None = Field(None, gt=0)
    """Number of servings planned for the meal; the meal's own servings when empty"""

    meal_changes: dict[UUID4, list[MealChange]] | None = None
    """Changes for this day by meal item id, applied after the meal's own; only with meal_id"""

    @field_serializer("meal_changes")
    def _serialize_meal_changes(
        self, meal_changes: dict[UUID4, list[MealChange]] | None, info: FieldSerializationInfo
    ) -> dict[str, list[dict]] | None:
        if meal_changes is None:
            return None
        return {str(item_id): dump_changes(changes, info) for item_id, changes in meal_changes.items()}

    @model_validator(mode="after")
    def recipe_or_meal_or_title(self) -> Self:
        if self.recipe_id and self.meal_id:
            raise ValueError("`recipe_id` and `meal_id` cannot both be set")
        if not (self.recipe_id or self.meal_id or self.title):
            raise ValueError(f"`recipe_id={self.recipe_id}`, `meal_id` or `title={self.title}` must be provided")
        if not self.meal_id:
            self.meal_changes = None

        # servings of an earlier meal must not stay behind when the entry switches to a recipe
        if self.meal_id is None:
            self.meal_servings = None

        return self

    _validate_end_date = field_validator("end_date")(validate_end_date)


class PlanEntryUpdate(PlanEntryCreate):
    id: int
    group_id: UUID
    user_id: UUID


class PlanEntrySave(PlanEntryCreate):
    group_id: UUID
    user_id: UUID
    model_config = ConfigDict(from_attributes=True)


class PlanEntryOut(PlanEntryUpdate, MealieOutModel):
    household_id: UUID
    position: int = 0
    recipe: RecipeSummary | None = None
    meal: MealSummary | None = None
    updated_at: datetime.datetime | None = UpdatedAtField(None)
    model_config = ConfigDict(from_attributes=True)

    @classmethod
    def loader_options(cls) -> list[LoaderOption]:
        return [
            selectinload(GroupMealPlan.recipe).options(*RecipeSummary.loader_options()),
            selectinload(GroupMealPlan.meal),
            selectinload(GroupMealPlan.user).load_only(User.household_id),
        ]


class PlanEntryPagination(PaginationBase):
    items: list[PlanEntryOut]
