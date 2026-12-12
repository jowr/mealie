from fastapi import HTTPException, status
from pydantic import UUID4

from mealie.repos.all_repositories import get_repositories
from mealie.repos.repository_factory import AllRepositories
from mealie.routes._base.permissions import not_found
from mealie.schema.household.meal import (
    MealCreate,
    MealExpanded,
    MealExpandedFood,
    MealExpandedRecipe,
    MealItemType,
    MealOut,
    MealSummary,
)
from mealie.schema.response import ErrorResponse

MAX_DEPTH = 10
"""How many meals may be nested when a meal is expanded"""


def _bad_request(message: str) -> HTTPException:
    return HTTPException(status.HTTP_400_BAD_REQUEST, detail=ErrorResponse.respond(message=message))


class MealService:
    def __init__(self, repos: AllRepositories):
        self.repos = repos
        self.meals = repos.household_meals
        # recipes of every household in the group may be used, so the household-scoped repo is too narrow
        self.group_recipes = get_repositories(repos.session, group_id=repos.group_id, household_id=None).recipes

    def validate(self, data: MealCreate, meal_id: UUID4 | None) -> None:
        """Raise 404 for a reference outside the caller's group or household and 400 for a cycle."""
        for item in data.items:
            if item.recipe_id and self.group_recipes.get_one(item.recipe_id, "id") is None:
                raise not_found()
            if item.food_id and self.repos.ingredient_foods.get_one(item.food_id) is None:
                raise not_found()
            if item.unit_id and self.repos.ingredient_units.get_one(item.unit_id) is None:
                raise not_found()
            if item.child_meal_id and self.meals.get_one(item.child_meal_id) is None:
                raise not_found()

        if meal_id is None:
            return  # a new meal cannot be anyone's child yet

        # walk down through the child meals; reaching this meal again means a cycle
        to_visit = [item.child_meal_id for item in data.items if item.child_meal_id]
        visited: set[UUID4] = set()
        while to_visit:
            child_id = to_visit.pop()
            if child_id == meal_id:
                raise _bad_request("A meal cannot contain itself, directly or through other meals.")
            if child_id in visited:
                continue
            visited.add(child_id)
            if child := self.meals.get_one(child_id):
                to_visit.extend(item.child_meal_id for item in child.items if item.child_meal_id)

    def expand(self, meal_id: UUID4, servings: float | None = None) -> MealExpanded:
        """Return the recipes, foods and notes of a meal, scaled to `servings` (default: the meal's own)."""
        meal = self.meals.get_one(meal_id)
        if meal is None:
            raise not_found()

        n = servings or meal.servings
        result = MealExpanded(meal=MealSummary.model_validate(meal), servings=n)
        self._expand_into(result, meal, n, depth=1)
        return result

    def _expand_into(self, result: MealExpanded, meal: MealOut, n: float, depth: int) -> None:
        if depth > MAX_DEPTH:
            raise _bad_request(f"Meals are nested more than {MAX_DEPTH} levels deep, probably a cycle.")

        for item in meal.items:  # already in position order
            match item.item_type:
                case MealItemType.recipe:
                    recipe = self.group_recipes.get_one(item.recipe_id, "id") if item.recipe_id else None
                    if recipe is None:
                        continue
                    # fall back to the meal's servings for a recipe that has none
                    recipe_servings = recipe.recipe_servings if recipe.recipe_servings > 0 else meal.servings
                    result.recipes.append(
                        MealExpandedRecipe(
                            meal_item_id=item.id,
                            recipe=item.recipe or recipe,
                            scale=item.scale * n / recipe_servings,
                            ingredients=recipe.recipe_ingredient,
                        )
                    )
                case MealItemType.food:
                    if item.food is None:
                        continue
                    result.foods.append(
                        MealExpandedFood(
                            meal_item_id=item.id,
                            food=item.food,
                            unit=item.unit,
                            quantity=(item.quantity or 0) * item.scale * n / meal.servings,
                            note=item.note,
                        )
                    )
                case MealItemType.note:
                    if item.note:
                        result.notes.append(item.note)
                case MealItemType.meal:
                    child = self.meals.get_one(item.child_meal_id) if item.child_meal_id else None
                    if child is not None:
                        self._expand_into(result, child, item.scale * n, depth + 1)
