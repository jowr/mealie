# Fork plan: meals, shopping lists and food-specific unit conversions

This fork (`jowr/mealie`) adds three things to Mealie:

1. Food-specific unit conversions (1 clove of garlic = 5 g, 1 onion = 150 g).
2. Meals: recipes, loose foods, notes and other meals combined into one meal
   that goes into the meal plan and onto a shopping list in one action.
3. Per-meal customisation: use an existing recipe in a meal and change it
   there, without touching or copying the recipe.

Everything fork-specific that is not code lives in this `chp/` folder.

## Rules for the fork

- `mealie-next` mirrors upstream and is never committed to. `chp/main` is the
  integration branch. Each phase has its own `chp/<topic>` branch, stacked on
  the previous one, with a pull request inside the fork.
- Keep the code clean enough to offer upstream later: follow the upstream
  `CLAUDE.md` (repository, service, controller; code generation; tests), and
  prefer additive changes (new tables, new routers, new pages). Every edit to
  an upstream file is a future merge conflict, so each phase lists them.
- Commits and branches follow the CHP rules: plain subject, no prefix, ASCII
  only, authored by Jorrit. No pull requests against upstream.
- Never hand-edit `frontend/app/lib/api/types/` or `tests/utils/api_routes/`.
  Run `PRODUCTION=false uv run python dev/code-generation/main.py routes`
  (and `types` where the frontend toolchain is installed). The `schema`
  generator reorders unrelated `__init__.py` files; revert those and keep
  only the lines for new classes.
- Migrations must work on SQLite and PostgreSQL. The home instance may run on
  either.

## Decisions (interview of 2026-12-12)

| Topic | Decision |
|---|---|
| Meal | Saved and reusable, household-scoped |
| Meal contents | Recipes, loose foods (quantity, unit), free-text notes, other meals |
| Scaling | Servings for the whole meal, plus a factor per item |
| Planner | One entry per meal |
| Changes to a recipe in a meal | Remove, change quantity, swap food, add ingredient |
| Where changes live | On the saved meal, and a planned day can adjust further |
| Planned days | Follow the saved meal, no snapshot |
| Cooking | Changed ingredients are shown from the meal, steps stay original |
| Customising a lone recipe | No. A one-recipe meal covers it |
| Shopping list unit | Larger unit (upstream), or the shopping unit set on the food |
| Foods without a unit | Conversions allowed ("1 onion = 150 g") |
| Entering conversions | Starter set, prompt when items fail to merge (stored), and a data page to correct them |
| Other uses of conversions | Show a recipe in grams; exact removal of a meal from a list |
| Data language | Danish |
| Review | One pull request per phase in the fork |
| Upstream | Nothing offered now, code kept clean for later |

Lead's calls: a meal cannot contain itself; changes address top-level
ingredients only (a sub-recipe line can be removed or rescaled as a whole); a
change whose ingredient no longer exists is ignored and reported as stale.

## What upstream already gives us (v3.32.0)

- Units have `standard_quantity` and `standard_unit` (pint = 2 cup). The
  shopping list merges two items of the same food when both units have
  standard data and pint can convert between them.
- An ingredient can reference another recipe (`referenced_recipe_id`). The
  shopping list expands it, scaled by the ingredient quantity.
- A meal plan entry holds one recipe and a scale. The frontend puts planned
  recipes on a list by posting `ShoppingListAddRecipeParamsBulk[]` to
  `POST /households/shopping/lists/{id}/recipe`.
- That endpoint accepts an optional `recipe_ingredients` list per recipe that
  replaces the recipe's own ingredients.
- Recipes have `recipe_servings`.

## Phase 1 - food-specific unit conversions (built)

Branch `chp/food-unit-conversions`.

Table `ingredient_food_unit_conversions` (`group_id`, `food_id`, `unit_id`,
`standard_quantity`, `standard_unit`), unique on food and unit, deleted with
its food or unit. CRUD at `/api/food-unit-conversions`, writes need
`Perm.GROUP_ORGANIZE`.

`ShoppingListService._unit_of(item)` returns a copy of the item's unit that
carries the conversion's standard data, so `can_merge` and `merge_items` work
unchanged: 2 clove + 10 g garlic = 4 clove. The loop that combines repeated
ingredients of one recipe now converts between units (it added them without
converting, an upstream bug).

Limits: tested on SQLite only; merging two foods or units deletes the
conversions of the one removed; frontend types not regenerated.

## Phase 2 - shopping units

Branch `chp/shopping-units`.

1. **Conversions without a unit.** `unit_id` becomes nullable: the row then
   means one piece of the food. One such row per food, enforced in the
   controller (a unique constraint does not cover NULL). `_unit_of` returns a
   synthetic unit for an item with a food, no unit and such a conversion; a
   merge that ends on it stores the item without a unit.
2. **Shopping unit per food.** Nullable `shopping_unit_id` on
   `ingredient_foods`, exposed on the food schemas. Items added to a list
   (created or merged by `bulk_create_items`) are converted to it when their
   unit converts; recipe reference quantities are converted with them. Manual
   edits of an item are left alone.
3. **Starter set.** Seed resource with typical weights for common foods,
   keyed by the seed keys of foods and units, so it works for every locale.
   `POST /api/groups/seeders/food-unit-conversions`. Existing rows and foods
   or units the group does not have are skipped.
4. **Missing conversions.** `GET /households/shopping/lists/{id}/missing-conversions`
   lists foods that have unchecked items in units that do not convert, with
   the units involved. `POST /households/shopping/lists/{id}/consolidate`
   merges whatever can now be merged. The frontend asks, stores the answer as
   a conversion and calls consolidate.

Upstream files edited: `ingredient.py` (column, nullable), food schemas,
`shopping_lists.py`, `controller_shopping_lists.py`, `controller_seeder.py`,
seeders, permission test.

Check: tests for each of the four points, including 2 onion + 300 g onion =
4 onion, and = 600 g when gram is the food's shopping unit; migrations run
up and down on SQLite and PostgreSQL.

Status: built. SQLite only; PostgreSQL could not be run in the build
workspace (no `pg_trgm`), so `ON DELETE SET NULL` on the shopping unit and
the migrations are unverified there. Merging foods or units now moves their
conversions to the kept one. Known gaps: two simultaneous requests can create
two piece conversions for one food; the current food editor does not send
`shoppingUnitId` yet and so clears it on save until phase 5.

## Phase 3 - meals

Branch `chp/meals`.

Tables:

- `meals`: `id`, `group_id`, `household_id`, `name`, `description`,
  `servings` (the number of people the meal is written for, > 0).
- `meal_items`: `id`, `meal_id`, `position`, `item_type` (`recipe`, `food`,
  `note`, `meal`), `scale` (default 1), `recipe_id`, `child_meal_id`,
  `food_id`, `unit_id`, `quantity`, `note`.
- `group_meal_plans` gains nullable `meal_id` and `meal_servings`.
- `shopping_list_meal_references`: `id`, `shopping_list_id`, `meal_id`
  (kept as null when the meal is deleted), `meal_name`, `servings`,
  `contributions` (JSON: what the meal added, per food and unit).

Scaling, for a target number of servings `n`:

- recipe item: `scale * n / recipe_servings`, or `scale * n / meal.servings`
  when the recipe has no servings;
- food item: `quantity * scale * n / meal.servings`;
- meal item: the child meal at `scale * n` servings.

`MealService.expand(meal, servings)` returns the flat result: recipes with
their scale and ingredients, loose foods, notes. It is the single source for
the shopping list, the API (`GET /households/meals/{id}/expanded`) and the
cooking view. A meal that contains itself, directly or through other meals,
is rejected on save.

API: CRUD at `/api/households/meals`. Meal plan entries accept `meal_id` and
`meal_servings`; `PlanEntryOut` returns the meal summary.

Shopping list:

- `POST /households/shopping/lists/{id}/meal` (`meal_id`, `servings`,
  optional `plan_entry_id` for the day's changes) expands the meal and adds
  everything through `get_shopping_list_items_from_recipe` and one
  `bulk_create_items`, so merging, conversions and shopping units apply
  across the whole meal. It stores a meal reference with its contributions.
- `POST /households/shopping/lists/{id}/meal/{reference_id}/delete` subtracts
  exactly those contributions (converted to each item's current unit) and
  lowers the recipe references. Exact as long as the items were not edited by
  hand in between.

Other upstream touch points: the daily timeline task counts the recipes of a
planned meal as made; iCal and webhooks get the meal name.

Check: meal CRUD, cycle rejected, scaling cases above, meal in the plan, add
to list equals adding its parts one by one, remove restores the list also
after merging with other items.

Status: built and reviewed. Limits: removal from a list is exact only while
the items were not edited by hand in between; deleting a meal deletes its
plan entries (as upstream does for recipes); expansion stops at 10 levels or
500 entries, checked on save for the meal itself but not for the meals that
contain it; SQLite only.

## Phase 4 - per-meal customisation

Branch `chp/meal-customisation`.

`meal_items.changes` and `group_meal_plans.meal_changes` (JSON). The plan
entry stores changes per meal item id; they are applied after the meal's own.

One change is one of:

| op | fields | effect |
|---|---|---|
| `remove` | `reference_id` | drop the ingredient |
| `set_quantity` | `reference_id`, `quantity`, optional `unit_id` | new quantity at recipe scale 1 |
| `replace` | `reference_id`, `food_id`, optional `quantity`, `unit_id`, `note` | swap the food, keep the rest unless given |
| `add` | `id`, `food_id`, `quantity`, optional `unit_id`, `note` | extra ingredient; `id` is its `reference_id` for later changes |

`apply_changes(ingredients, changes)` returns the new ingredient list and the
stale changes. `MealService.expand` applies it, so the shopping list and the
cooking view get the changed recipe without further code. Each expanded
ingredient is marked as original, changed or added.

Check: unit tests per op, stale reference, two layers (meal, then day); one
integration test from changes to shopping list.

Status: built and reviewed. A PUT of a plan entry replaces its day changes
like every other field. Day changes whose meal item no longer exists are
returned as `unmatched_change_item_ids`. The backup restore was fixed so rows
with JSON columns survive (upstream replaced such a row by its JSON value).

## Phase 5 - frontend

Branch `chp/frontend`.

- Conversions data page (`pages/group/data/food-unit-conversions.vue`),
  seed button, shopping unit field on the food dialog.
- Shopping list: prompt for missing conversions, consolidate, meal references
  with remove.
- Meals: list and editor (`pages/household/meals/`), sidebar entry, item
  editor for recipes, foods, notes and meals, changes editor per recipe.
- Planner: pick a meal in the entry dialog, meal card on the day, day-level
  changes, add meal to shopping list.
- Meal cooking view: per recipe the changed ingredients and the steps.
- Recipe page: show in grams.
- Text in `en-US.json` only (upstream rule); Danish strings come later.

Status: built and reviewed. Checked with eslint, vitest (924 tests), a
production build and screenshots of every screen on desktop and phone width.
Not checked: Vue templates are not type-checked in the build workspace (no
vue-tsc there; run `mise run ui:check` and `nuxi typecheck` locally), the
seed button was not clicked against seeded data, drag and drop in the meal
editor was not exercised (the up and down buttons were). The planner's
"random" action and the home page do not know meals. Danish strings are not
written.

## Phase 6 - deploy

Branch `chp/deploy`. `chp/DEPLOY.md` describes how to build the Docker image
from `chp/main`, switch the running instance (backup first) and take a new
upstream release. The image was not built in the build workspace (no Docker
there), and nothing was run on PostgreSQL.

## How the work is split

The lead session writes the design and a task text per piece, checks the
result, runs the tests and commits. Implementation and exploration agents run
on Sonnet, one piece at a time when pieces share files. A fresh Sonnet
reviewer reads each diff without the plan. Agents do not commit.

Backend environment in the cloud workspace: `UV_FROZEN=1 uv sync --python
3.14 --extra pgsql --group dev --no-install-package python-ldap`, a stub
`ldap` package in the virtual environment, tests with `uv run --no-sync
pytest`. The LDAP and NLP parser tests cannot run there. On a normal machine
use `mise run setup` and `mise run py:test`.
