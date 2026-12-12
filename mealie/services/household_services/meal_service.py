from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from typing import cast

from fastapi import HTTPException, status
from pydantic import UUID4

from mealie.repos.all_repositories import get_repositories
from mealie.repos.repository_factory import AllRepositories
from mealie.routes._base.permissions import bad_request, not_found
from mealie.schema.household.meal import (
    MealChange,
    MealChangeOp,
    MealCreate,
    MealExpanded,
    MealExpandedFood,
    MealExpandedRecipe,
    MealItemCreate,
    MealItemOut,
    MealItemType,
    MealSummary,
)
from mealie.schema.recipe.recipe_ingredient import IngredientFoodOut, IngredientUnitOut, RecipeIngredient
from mealie.schema.response import ErrorResponse

MAX_DEPTH = 10
"""How many meals may be nested when a meal is expanded"""

MAX_ENTRIES = 500
"""How many items (recipes, foods, notes and child meals) one expansion may go through"""


class MealExpansionError(Exception):
    """A meal cannot be expanded: it contains itself or is nested too deep or too wide."""


@dataclass
class AppliedChanges:
    ingredients: list[RecipeIngredient]
    states: dict[UUID4, str] = field(default_factory=dict)
    """reference_id to "changed" or "added"""
    removed: list[RecipeIngredient] = field(default_factory=list)
    stale: list[MealChange] = field(default_factory=list)


def _rebuild(ingredient: RecipeIngredient, **updates) -> RecipeIngredient:
    """Return a copy of an ingredient with the updates applied and its display text derived again."""
    return RecipeIngredient(**{**ingredient.model_dump(exclude={"display"}), **updates})


def apply_changes(
    ingredients: list[RecipeIngredient],
    changes: list[MealChange],
    foods_by_id: dict[UUID4, IngredientFoodOut],
    units_by_id: dict[UUID4, IngredientUnitOut],
) -> AppliedChanges:
    """
    Apply changes in order to the top-level ingredients of a recipe and return the result.

    A change that matches no current ingredient, or names a food or unit missing from the lookups,
    is not applied and is returned as stale. The passed ingredients are not modified.
    """
    result = AppliedChanges(ingredients=list(ingredients))
    added_ids: set[UUID4] = set()

    for change in changes:
        index = next((i for i, ing in enumerate(result.ingredients) if ing.reference_id == change.reference_id), None)
        food = foods_by_id.get(change.food_id) if change.food_id else None
        unit = units_by_id.get(change.unit_id) if change.unit_id else None
        unknown_lookup = (change.food_id and food is None) or (change.unit_id and unit is None)

        if unknown_lookup or (change.op != MealChangeOp.add and index is None):
            result.stale.append(change)
            continue

        if change.op == MealChangeOp.add:
            if any(ing.reference_id == change.id for ing in result.ingredients):  # the id must stay unique
                result.stale.append(change)
                continue
            result.ingredients.append(
                RecipeIngredient(
                    reference_id=change.id, food=food, unit=unit, quantity=change.quantity, note=change.note
                )
            )
            result.states[change.id] = "added"
            added_ids.add(change.id)
            continue

        assert index is not None  # checked above for every op but add
        old = result.ingredients[index]
        if change.op == MealChangeOp.remove:
            del result.ingredients[index]
            result.states.pop(old.reference_id, None)
            if old.reference_id not in added_ids:  # dropping an added line leaves nothing to report
                result.removed.append(old)
            continue

        if change.op == MealChangeOp.set_quantity:
            new = _rebuild(old, quantity=change.quantity, unit=unit or old.unit)
        else:  # replace; the line becomes a plain food, so a sub-recipe reference goes
            new = _rebuild(
                old,
                food=food,
                quantity=old.quantity if change.quantity is None else change.quantity,
                unit=unit or old.unit,
                note=old.note if change.note is None else change.note,
                referenced_recipe=None,
            )
        result.ingredients[index] = new
        result.states.setdefault(new.reference_id, "changed")

    return result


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
            self.validate_changes(item.changes)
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

    def validate_changes(self, changes: list[MealChange]) -> None:
        """Raise 400 for a repeated change id and 404 for a food or unit of another group."""
        # reference_id is not checked, a recipe edit can stale it
        if len({change.id for change in changes}) < len(changes):
            raise bad_request("Two changes have the same id.")
        for change in changes:
            if change.food_id and self.repos.ingredient_foods.get_one(change.food_id) is None:
                raise not_found()
            if change.unit_id and self.repos.ingredient_units.get_one(change.unit_id) is None:
                raise not_found()

    def validate_plan_changes(self, meal_id: UUID4, meal_changes: dict[UUID4, list[MealChange]]) -> None:
        """Raise 422 for a key that is no item of the meal or its child meals, and see validate_changes."""
        item_ids: set[UUID4] = set()
        visited: set[UUID4] = set()
        to_visit = [meal_id]
        while to_visit:  # the meal and its child meals
            meal = self.meals.get_one(to_visit.pop())
            if meal is None or meal.id in visited:
                continue
            visited.add(meal.id)
            item_ids.update(item.id for item in meal.items)
            to_visit.extend(item.child_meal_id for item in meal.items if item.child_meal_id)

        for item_id, changes in meal_changes.items():
            if item_id not in item_ids:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=ErrorResponse.respond(message=f"{item_id} is not an item of the meal or its child meals."),
                )
            self.validate_changes(changes)

    def expand_plan_entry(self, meal_id: UUID4, servings: float | None, plan_entry_id: int | None) -> MealExpanded:
        """
        Expand a meal; with a plan entry of the household that references it, use its servings and changes.

        `servings` defaults to those of the plan entry, then to those of the meal.
        """
        plan_changes = None
        if plan_entry_id is not None:
            entry = self.repos.meals.get_one(plan_entry_id)
            if entry is None or entry.meal_id != meal_id:
                raise not_found()
            servings = servings or entry.meal_servings
            plan_changes = entry.meal_changes
        return self.expand(meal_id, servings, plan_changes)

    def expand(
        self,
        meal_id: UUID4,
        servings: float | None = None,
        plan_changes: dict[UUID4, list[MealChange]] | None = None,
    ) -> MealExpanded:
        """
        Return the recipes, foods and notes of a meal, scaled to `servings` (default: the meal's own).

        `plan_changes` are changes by meal item id from a planned day; they come after the item's own changes.
        Keys that matched no recipe item are listed in `unmatched_change_item_ids`.
        """
        meal = self.meals.get_one(meal_id)
        if meal is None:
            raise not_found()

        plan_changes = plan_changes or {}
        matched: set[UUID4] = set()
        n = servings or meal.servings
        result = MealExpanded(meal=MealSummary.model_validate(meal), servings=n)
        for meal_servings, n_item, walked in self._walk(meal.servings, meal.items, n):
            item = cast(MealItemOut, walked)  # the items of a saved meal carry their recipe, food and unit
            match item.item_type:
                case MealItemType.recipe:
                    recipe = self.group_recipes.get_one(item.recipe_id, "id") if item.recipe_id else None
                    if recipe is None:
                        continue
                    matched.add(item.id)
                    # fall back to the meal's servings for a recipe that has none
                    recipe_servings = recipe.recipe_servings if recipe.recipe_servings > 0 else meal_servings
                    applied = self._apply_item_changes(
                        recipe.recipe_ingredient, item.changes + plan_changes.get(item.id, [])
                    )
                    result.recipes.append(
                        MealExpandedRecipe(
                            meal_item_id=item.id,
                            recipe=item.recipe or recipe,
                            scale=item.scale * n_item / recipe_servings,
                            ingredients=applied.ingredients,
                            ingredient_states=applied.states,
                            removed_ingredients=applied.removed,
                            stale_changes=applied.stale,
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
        result.unmatched_change_item_ids = [item_id for item_id in plan_changes if item_id not in matched]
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

    def _apply_item_changes(self, ingredients: list[RecipeIngredient], changes: list[MealChange]) -> AppliedChanges:
        # a food or unit deleted since the change was saved is not found, and the change goes stale
        foods = {c.food_id: f for c in changes if c.food_id and (f := self.repos.ingredient_foods.get_one(c.food_id))}
        units = {c.unit_id: u for c in changes if c.unit_id and (u := self.repos.ingredient_units.get_one(c.unit_id))}
        return apply_changes(ingredients, changes, foods, units)
