from collections.abc import Iterable, Iterator
from typing import cast

from pydantic import UUID4

from mealie.repos.all_repositories import get_repositories
from mealie.repos.repository_factory import AllRepositories
from mealie.routes._base.permissions import not_found
from mealie.schema.household.meal import (
    MealCreate,
    MealExpanded,
    MealExpandedFood,
    MealExpandedRecipe,
    MealItemCreate,
    MealItemOut,
    MealItemType,
    MealSummary,
)

MAX_DEPTH = 10
"""How many meals may be nested when a meal is expanded"""

MAX_ENTRIES = 500
"""How many items (recipes, foods, notes and child meals) one expansion may go through"""


class MealExpansionError(Exception):
    """A meal cannot be expanded: it contains itself or is nested too deep or too wide."""


class MealService:
    def __init__(self, repos: AllRepositories):
        self.repos = repos
        self.meals = repos.household_meals
        # recipes of every household in the group may be used, so the household-scoped repo is too narrow
        self.group_recipes = get_repositories(repos.session, group_id=repos.group_id, household_id=None).recipes

    def validate(self, data: MealCreate, meal_id: UUID4 | None) -> None:
        """Raise 404 for a reference outside the caller's scope and MealExpansionError for a meal that cannot expand."""
        for item in data.items:
            if item.recipe_id and self.group_recipes.get_one(item.recipe_id, "id") is None:
                raise not_found()
            if item.food_id and self.repos.ingredient_foods.get_one(item.food_id) is None:
                raise not_found()
            if item.unit_id and self.repos.ingredient_units.get_one(item.unit_id) is None:
                raise not_found()
            if item.child_meal_id and self.meals.get_one(item.child_meal_id) is None:
                raise not_found()

        if meal_id is not None:  # a new meal cannot be anyone's child yet
            # walk down through the child meals; reaching this meal again means a cycle
            to_visit = [item.child_meal_id for item in data.items if item.child_meal_id]
            visited: set[UUID4] = set()
            while to_visit:
                child_id = to_visit.pop()
                if child_id == meal_id:
                    raise MealExpansionError("A meal cannot contain itself, directly or through other meals.")
                if child_id in visited:
                    continue
                visited.add(child_id)
                if child := self.meals.get_one(child_id):
                    to_visit.extend(item.child_meal_id for item in child.items if item.child_meal_id)

        # a meal that saves must always be expanded later, so run the same walk the expansion does.
        # Cost: a change to a child meal is not checked against the meals that contain it.
        for _ in self._walk(data.servings, data.items, data.servings):
            pass

    def expand(self, meal_id: UUID4, servings: float | None = None) -> MealExpanded:
        """Return the recipes, foods and notes of a meal, scaled to `servings` (default: the meal's own)."""
        meal = self.meals.get_one(meal_id)
        if meal is None:
            raise not_found()

        n = servings or meal.servings
        result = MealExpanded(meal=MealSummary.model_validate(meal), servings=n)
        for meal_servings, n_item, walked in self._walk(meal.servings, meal.items, n):
            item = cast(MealItemOut, walked)  # the items of a saved meal carry their recipe, food and unit
            match item.item_type:
                case MealItemType.recipe:
                    recipe = self.group_recipes.get_one(item.recipe_id, "id") if item.recipe_id else None
                    if recipe is None:
                        continue
                    # fall back to the meal's servings for a recipe that has none
                    recipe_servings = recipe.recipe_servings if recipe.recipe_servings > 0 else meal_servings
                    result.recipes.append(
                        MealExpandedRecipe(
                            meal_item_id=item.id,
                            recipe=item.recipe or recipe,
                            scale=item.scale * n_item / recipe_servings,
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
                            quantity=(item.quantity or 0) * item.scale * n_item / meal_servings,
                            note=item.note,
                        )
                    )
                case MealItemType.note:
                    if item.note:
                        result.notes.append(item.note)
        return result

    def _walk(
        self, meal_servings: float, items: Iterable[MealItemCreate], n: float
    ) -> Iterator[tuple[float, float, MealItemCreate]]:
        """Yield (servings of the owning meal, servings to scale to, item) for every recipe, food and note."""
        visited = 0

        def walk(meal_servings: float, items: Iterable[MealItemCreate], n: float, depth: int):
            nonlocal visited
            if depth > MAX_DEPTH:
                raise MealExpansionError(f"Meals are nested more than {MAX_DEPTH} levels deep, probably a cycle.")

            for item in items:  # already in position order
                # child meals count too, so a wide tree of empty meals is also stopped
                visited += 1
                if visited > MAX_ENTRIES:
                    raise MealExpansionError(f"A meal may not expand to more than {MAX_ENTRIES} entries.")

                if item.item_type != MealItemType.meal:
                    yield meal_servings, n, item
                elif item.child_meal_id and (child := self.meals.get_one(item.child_meal_id)):
                    yield from walk(child.servings, child.items, item.scale * n, depth + 1)

        yield from walk(meal_servings, items, n, depth=1)
