# Fork plan: meals, shopping lists and food-specific unit conversions

This fork (`jowr/mealie`) adds three things to Mealie:

1. Food-specific unit conversions (1 clove of garlic = 5 g).
2. Meals: two or more recipes combined into one meal that goes into the meal
   plan and onto a shopping list in one action.
3. Per-meal customisation: use an existing recipe in a meal and change it
   there, without touching or copying the recipe.

Everything fork-specific that is not code lives in this `chp/` folder.

## Rules for the fork

- `mealie-next` mirrors upstream and is never committed to. Work happens on
  `chp/<topic>` branches. `chp/main` is the integration branch (created when
  the first feature is merged) and is rebased on each upstream release.
- Additive changes only where possible: new tables, new routers, new pages.
  Every edit to an upstream file is a future merge conflict, so each phase
  below lists the upstream files it edits and why.
- Follow the upstream `CLAUDE.md` for architecture (repository, service,
  controller), code generation and tests. Commits and branches follow the CHP
  rules: plain subject, no prefix, ASCII only, authored by Jorrit.
- Never hand-edit generated files (`mealie/schema/**/__init__.py`,
  `frontend/app/lib/api/types/`, `tests/utils/api_routes/`). Run
  `uv run python dev/code-generation/main.py` instead.
- Phase 1 is written so it could be offered upstream. Phases 2 and 3 are
  fork-only until the design has settled.

## What upstream already gives us (v3.32.0)

- Units have `standard_quantity` and `standard_unit` (pint = 2 cup). The
  shopping list merges two items of the same food when both units have
  standard data and pint can convert between them
  (`ShoppingListService.can_merge` and `merge_items`).
- An ingredient can reference another recipe (`referenced_recipe_id`). The
  shopping list expands it, scaled by the ingredient quantity.
- A meal plan entry holds one recipe and a scale. Nothing in the backend puts
  a meal plan on a shopping list, the frontend does it by posting
  `ShoppingListAddRecipeParamsBulk[]` to `POST /shopping/lists/{id}/recipe`.
- That endpoint accepts an optional `recipe_ingredients` list per recipe that
  replaces the recipe's own ingredients. This is the hook for phase 3.

## Phase 0 - setup (done)

- Fork attached, branch model above.
- Backend environment: `UV_FROZEN=1 uv sync --python 3.14 --extra pgsql
  --group dev`. In the cloud workspace `python-ldap` cannot be built, so it is
  skipped (`--no-install-package python-ldap`) and replaced by a stub in the
  virtual environment. Tests then run with `uv run --no-sync pytest`. On a
  normal machine use `mise run setup` and `mise run py:test`.

## Phase 1 - food-specific unit conversions

Branch `chp/food-unit-conversions`.

### Design

A conversion says: for this food, one of this unit equals this standard
quantity. It is the unit's `standard_quantity` / `standard_unit` pair, but
specific to one food.

Table `ingredient_food_unit_conversions`:

| column | type | note |
|---|---|---|
| `id` | GUID | primary key |
| `group_id` | GUID, FK groups | same scoping as foods and units |
| `food_id` | GUID, FK ingredient_foods | not null |
| `unit_id` | GUID, FK ingredient_units | not null |
| `standard_quantity` | float | > 0 |
| `standard_unit` | string | one of `StandardizedUnitType` |

Unique on (`food_id`, `unit_id`). Rows are deleted with their food or unit.

API: CRUD at `/api/food-unit-conversions`, reads for any user, writes need
`Perm.GROUP_ORGANIZE` (same as units and foods).

Shopping list: `ShoppingListService._unit_of(item)` returns the item's unit.
When a conversion exists for the item's food and unit, it returns a copy of
the unit that carries the conversion's standard data. `can_merge` and
`merge_items` then work unchanged: "2 cloves garlic" and "10 g garlic" merge
into "4 cloves garlic".

Cost and limits of this design:

- The merged item is expressed in the larger of the two units (upstream
  behaviour), so the list says 4 cloves, not 20 g. A preferred shopping unit
  per food is an open point.
- A conversion needs a unit. "1 onion" with no unit cannot be converted yet.
- When two foods or two units are merged, the conversions of the one that is
  removed are deleted, not moved.
- The conversion is used by the shopping list only. Showing a recipe in grams
  comes with the frontend work in phase 4.

### Upstream files edited

- `mealie/db/models/recipe/ingredient.py`: relationship on food and unit so
  the rows are deleted with their parent.
- `mealie/db/models/recipe/__init__.py`, `mealie/repos/repository_factory.py`,
  `mealie/routes/unit_and_foods/__init__.py`: registration, one line each.
- `mealie/services/household_services/shopping_lists.py`: `_unit_of`, and the
  loop in `get_shopping_list_items_from_recipe` that combines repeated
  ingredients of one recipe. That loop added quantities of different units
  without converting (an upstream bug, 1 cup + 100 ml gave 101 cup). It now
  converts, which conversions need because they make the case common.
- `tests/integration_tests/test_route_permissions.py`: the three write routes.

### Check

- `pytest tests/integration_tests/user_recipe_tests/test_food_unit_conversions.py`
  passes (CRUD, duplicate rejected, bad input rejected, deleted with the food).
- A shopping list test merges 2 cloves and 10 g of the same food into one item
  and leaves a food without conversion unmerged.
- `pytest tests/unit_tests/test_alembic.py` and the existing shopping list,
  unit, food and backup tests still pass.

### Status

Backend built and pushed on `chp/food-unit-conversions`. The feature tests,
the other shopping list, unit, food, permission, migration-order and backup
tests pass on SQLite, ruff and mypy are clean.

Not done or not checked:

- Not run against PostgreSQL.
- Frontend TypeScript types are not regenerated (the generator needs the
  frontend toolchain). Do it with the data page in phase 4.
- No test deletes a whole group that has conversions.
- In the cloud workspace the LDAP tests and the NLP parser tests cannot run
  (missing system library and NLTK data). They do not touch this feature.

## Phase 2 - meals

Branch `chp/meals`. Details to be specified with Jorrit before building, the
points below are the proposal.

### Design

- `meals` table: `id`, `group_id`, `household_id`, `name`, `description`.
  Household-scoped with its own `household_id` column (the recipe-actions
  pattern), not through the user.
- `meal_recipes` table: `id`, `meal_id`, `position`, `recipe_id`,
  `recipe_scale`. Recipes from any household in the group are allowed, as in
  the meal plan.
- API: CRUD at `/api/households/meals`.
- Meal plan: nullable `meal_id` on `group_meal_plans`, so an entry is a
  recipe, a meal or a note. `PlanEntryOut` gains `meal`.
- Shopping list: `POST /api/households/shopping/lists/{id}/meal` takes a meal
  id and a scale. The service loops over the meal's recipes and reuses
  `get_shopping_list_items_from_recipe` and one `bulk_create_items`, so
  merging and conversions apply across the whole meal.

### Known traps

- Shopping list references are keyed by recipe id. A meal on a list shows up
  as its recipes, and removal is per recipe. A separate meal reference is only
  needed if "remove this meal from the list" must be exact.
- The daily timeline task only handles `mealplan.recipe`. It must be extended
  so recipes cooked as part of a meal count as made.
- `PlanEntryOut` feeds webhooks and the iCal export, so a new field changes
  those payloads.
- `PlanEntryCreate` requires a recipe or a title. The validator must accept a
  meal as well.

### Upstream files edited

`household.py` and `group.py` (relationships), `mealplan.py`,
`schema/meal_plan/new_meal.py`, `controller_mealplan.py`,
`shopping_lists.py` (one new method), `controller_shopping_lists.py` (one new
route), `create_timeline_events.py`, registration files as in phase 1.

### Check

Integration tests: meal CRUD, meal in the meal plan, meal added to a shopping
list gives the same items as adding its recipes one by one at the same scales.

## Phase 3 - per-meal customisation

Branch `chp/meal-customisation`, on top of phase 2.

### Design

Each `meal_recipes` row gets a list of changes, stored as JSON, keyed by the
ingredient's `reference_id`:

- `remove`: drop the ingredient.
- `rescale`: multiply its quantity by a factor.
- `replace`: use another ingredient in its place.
- `add`: an extra ingredient that is not in the recipe.

One function, `apply_changes(recipe_ingredients, changes)`, returns the
resulting ingredient list. The shopping list gets it through the existing
`recipe_ingredients` argument, so its code does not change. The recipe itself
is never copied, so later edits to the recipe still come through.

### Known traps

- `reference_id` survives normal recipe edits, but a deleted ingredient leaves
  a change that points nowhere. Such changes are ignored and reported in the
  API response, they do not raise.
- Ingredients inside a referenced sub-recipe cannot be addressed by one
  `reference_id`. First version: top-level ingredients only.
- A `replace` or `add` that references a recipe could create a loop. Rejected
  in the first version.
- When the client passes ingredients, upstream no longer skips "on hand"
  foods. The meal path must decide this explicitly.

### Check

Unit tests for `apply_changes` (each operation, a stale reference, an empty
list) and one integration test: a meal with a removed and a rescaled
ingredient produces the expected shopping list.

## Phase 4 - frontend

Branch per page. Needs a machine that can run the app, so this phase is
better done in Claude Code locally with the `frontend-e2e` skill.

- Conversions: data page `pages/group/data/food-unit-conversions.vue` built on
  `GroupDataPage`, with a store and API client copied from units. Edits
  `client-user.ts`, `store/index.ts`, `pages/group/data.vue`, `en-US.json`.
- Meals: `pages/household/meals/` (list and editor), sidebar entry in
  `DefaultLayout.vue`, meal picker in `GroupMealPlanEntryDialog.vue`, meal
  card in `MealPlanDay.vue`.
- Add meal to shopping list: reuse `RecipeDialogAddToShoppingList.vue`, one
  section per recipe of the meal.
- Customisation editor: new `Domain/Meal/MealIngredientEditor.vue` on top of
  the existing recipe ingredient components.
- Only `en-US.json` is edited for text.

## Phase 5 - run it at home

Docker image built from `chp/main`, database migrated from the running Mealie
instance (take a backup first), and a note on how to rebase on a new upstream
release.

## Open points

1. Preferred shopping unit per food (always grams for garlic, for example).
2. Conversions for foods used without a unit ("1 onion").
3. Should a meal be reusable (a saved "Sunday roast") or only exist inside one
   meal plan entry? The plan assumes reusable.
4. Does a meal need its own servings count, or only a scale per recipe?
5. Should seed data ship some common conversions (garlic, onion, egg)?
6. Offer phase 1 upstream? It would need upstream's PR rules (conventional
   commit title, Simplified Technical English).

## How the work is split

The lead session writes the design and a task text per piece, checks the
result, runs the tests and commits. Implementation and exploration agents run
on Sonnet, one piece at a time when pieces share files. A fresh Sonnet
reviewer reads each diff without the plan. Agents do not commit.
