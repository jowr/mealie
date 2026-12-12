from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from mealie.db.models.household.meal import MealItem
from mealie.schema.recipe.recipe import RecipeDraft, RecipeOut
from mealie.schema.recipe.recipe_ingredient import IngredientFoodSave, IngredientUnitSave, RecipeIngredient
from mealie.services.household_services import meal_service
from mealie.services.household_services.meal_service import MAX_DEPTH, MealExpansionError, MealService
from tests.utils import api_routes, assert_deserialize
from tests.utils.factories import random_string
from tests.utils.fixture_schemas import TestUser


def new_recipe(user: TestUser, recipe_servings: float = 0, **kwargs) -> RecipeOut:
    return user.repos.recipes.create(
        RecipeDraft(
            user_id=user.user_id,
            group_id=UUID(user.group_id),
            name=random_string(),
            recipe_servings=recipe_servings,
            **kwargs,
        )
    )


def new_food(user: TestUser):
    return user.repos.ingredient_foods.create(IngredientFoodSave(name=random_string(), group_id=user.group_id))


def new_unit(user: TestUser):
    return user.repos.ingredient_units.create(IngredientUnitSave(name=random_string(), group_id=user.group_id))


def post_meal(api_client: TestClient, user: TestUser, items: list[dict] | None = None, expected=201, **fields) -> dict:
    payload = {"name": random_string(), "servings": 4, "items": items or [], **fields}
    response = api_client.post(api_routes.households_meals, json=payload, headers=user.token)
    return assert_deserialize(response, expected)


def put_meal(api_client: TestClient, user: TestUser, meal: dict, items: list[dict], expected=200, **fields) -> dict:
    payload = {"name": meal["name"], "servings": meal["servings"], "items": items, **fields}
    response = api_client.put(api_routes.households_meals_item_id(meal["id"]), json=payload, headers=user.token)
    return assert_deserialize(response, expected)


def get_meal(api_client: TestClient, user: TestUser, meal_id: str, expected=200) -> dict:
    response = api_client.get(api_routes.households_meals_item_id(meal_id), headers=user.token)
    return assert_deserialize(response, expected)


def expand(api_client: TestClient, user: TestUser, meal_id: str, servings: float | None = None, expected=200) -> dict:
    params = {} if servings is None else {"servings": servings}
    response = api_client.get(api_routes.households_meals_item_id_expanded(meal_id), params=params, headers=user.token)
    return assert_deserialize(response, expected)


# ==================================================================================================================
# CRUD


def test_meal_crud(api_client: TestClient, unique_user: TestUser):
    recipe = new_recipe(unique_user)
    food = new_food(unique_user)
    unit = new_unit(unique_user)
    child = post_meal(api_client, unique_user)

    items = [
        {"itemType": "note", "note": "buy bread"},
        {"itemType": "recipe", "recipeId": str(recipe.id), "scale": 2},
        {"itemType": "food", "foodId": str(food.id), "unitId": str(unit.id), "quantity": 150},
        {"itemType": "meal", "childMealId": child["id"]},
    ]
    meal = post_meal(api_client, unique_user, items, description="a test")
    assert meal["groupId"] == unique_user.group_id
    assert meal["householdId"] == unique_user.household_id
    assert meal["description"] == "a test"

    meal = get_meal(api_client, unique_user, meal["id"])
    assert [item["itemType"] for item in meal["items"]] == ["note", "recipe", "food", "meal"]
    assert [item["position"] for item in meal["items"]] == [0, 1, 2, 3]
    note_item, recipe_item, food_item, meal_item = meal["items"]
    assert note_item["note"] == "buy bread"
    assert recipe_item["recipe"]["id"] == str(recipe.id)
    assert recipe_item["scale"] == 2
    assert food_item["food"]["id"] == str(food.id)
    assert food_item["unit"]["id"] == str(unit.id)
    assert food_item["quantity"] == 150
    assert meal_item["childMeal"]["id"] == child["id"]

    # update replaces the list: the note is gone, the order follows the new list, a kept id survives
    new_items = [
        {"id": food_item["id"], "itemType": "food", "foodId": str(food.id), "quantity": 5},
        {"itemType": "recipe", "recipeId": str(recipe.id)},
    ]
    updated = put_meal(api_client, unique_user, meal, new_items, name="renamed")
    assert updated["name"] == "renamed"
    assert [item["itemType"] for item in updated["items"]] == ["food", "recipe"]
    assert updated["items"][0]["id"] == food_item["id"]
    assert updated["items"][0]["unit"] is None

    swapped = put_meal(api_client, unique_user, updated, list(reversed(new_items[:1] + new_items[1:])))
    assert [item["itemType"] for item in swapped["items"]] == ["recipe", "food"]
    assert [item["position"] for item in swapped["items"]] == [0, 1]

    listing = assert_deserialize(api_client.get(api_routes.households_meals, headers=unique_user.token), 200)
    assert meal["id"] in [m["id"] for m in listing["items"]]
    found = assert_deserialize(
        api_client.get(api_routes.households_meals, params={"search": "renamed"}, headers=unique_user.token), 200
    )
    assert [m["id"] for m in found["items"]] == [meal["id"]]

    assert (
        api_client.delete(api_routes.households_meals_item_id(meal["id"]), headers=unique_user.token).status_code == 200
    )
    get_meal(api_client, unique_user, meal["id"], expected=404)


def test_meal_item_id_of_another_meal_is_not_taken(api_client: TestClient, unique_user: TestUser):
    food = new_food(unique_user)
    other = post_meal(api_client, unique_user, [{"itemType": "food", "foodId": str(food.id)}])
    mine = post_meal(api_client, unique_user)

    stolen_id = other["items"][0]["id"]
    put_meal(api_client, unique_user, mine, [{"id": stolen_id, "itemType": "note", "note": "x"}])

    assert len(get_meal(api_client, unique_user, other["id"])["items"]) == 1
    assert get_meal(api_client, unique_user, mine["id"])["items"][0]["id"] != stolen_id


# ==================================================================================================================
# Validation


def test_meal_item_type_validation(api_client: TestClient, unique_user: TestUser):
    bad_items = [
        {"itemType": "recipe"},
        {"itemType": "food"},
        {"itemType": "meal"},
        {"itemType": "note"},
        {"itemType": "note", "note": "  "},
        {"itemType": "bogus", "note": "x"},
    ]
    for item in bad_items:
        post_meal(api_client, unique_user, [item], expected=422)


def test_meal_numbers_and_name_validation(api_client: TestClient, unique_user: TestUser):
    post_meal(api_client, unique_user, servings=0, expected=422)
    post_meal(api_client, unique_user, [{"itemType": "note", "note": "x", "scale": 0}], expected=422)
    post_meal(api_client, unique_user, name="", expected=422)
    post_meal(api_client, unique_user, name="   ", expected=422)
    post_meal(
        api_client,
        unique_user,
        [{"itemType": "food", "foodId": str(new_food(unique_user).id), "quantity": -1}],
        expected=422,
    )


def test_meal_item_clears_fields_of_other_types(api_client: TestClient, unique_user: TestUser):
    recipe = new_recipe(unique_user)
    food = new_food(unique_user)
    item = {"itemType": "recipe", "recipeId": str(recipe.id), "foodId": str(food.id), "quantity": 3, "note": "n"}
    saved = post_meal(api_client, unique_user, [item])["items"][0]
    assert saved["foodId"] is None
    assert saved["quantity"] is None
    assert saved["note"] == "n"

    # a food item without a quantity gets 1
    saved = post_meal(api_client, unique_user, [{"itemType": "food", "foodId": str(food.id)}])["items"][0]
    assert saved["quantity"] == 1


def test_meal_references_of_other_group_or_household(
    api_client: TestClient, unique_user: TestUser, h2_user: TestUser, g2_user: TestUser
):
    other_meal = post_meal(api_client, h2_user)

    foreign = [
        {"itemType": "recipe", "recipeId": str(new_recipe(g2_user).id)},
        {"itemType": "food", "foodId": str(new_food(g2_user).id)},
        {"itemType": "food", "foodId": str(new_food(unique_user).id), "unitId": str(new_unit(g2_user).id)},
        {"itemType": "meal", "childMealId": other_meal["id"]},
    ]
    for item in foreign:
        post_meal(api_client, unique_user, [item], expected=404)

    mine = post_meal(api_client, unique_user)
    for item in foreign:
        put_meal(api_client, unique_user, mine, [item], expected=404)

    # a recipe of another household in the same group is fine
    h2_recipe = new_recipe(h2_user)
    post_meal(api_client, unique_user, [{"itemType": "recipe", "recipeId": str(h2_recipe.id)}])


def test_meal_cycle_is_rejected(api_client: TestClient, unique_user: TestUser):
    a = post_meal(api_client, unique_user)
    b = post_meal(api_client, unique_user, [{"itemType": "meal", "childMealId": a["id"]}])
    c = post_meal(api_client, unique_user, [{"itemType": "meal", "childMealId": b["id"]}])

    # a contains b contains c would be fine, but c contains b contains a: a may not contain c
    put_meal(api_client, unique_user, a, [{"itemType": "meal", "childMealId": c["id"]}], expected=400)
    put_meal(api_client, unique_user, a, [{"itemType": "meal", "childMealId": b["id"]}], expected=400)
    put_meal(api_client, unique_user, a, [{"itemType": "meal", "childMealId": a["id"]}], expected=400)

    assert get_meal(api_client, unique_user, a["id"])["items"] == []


def test_meal_nested_deeper_than_the_limit_is_rejected(api_client: TestClient, unique_user: TestUser):
    meal = post_meal(api_client, unique_user, [{"itemType": "note", "note": "x"}])
    for _ in range(MAX_DEPTH - 1):
        meal = post_meal(api_client, unique_user, [{"itemType": "meal", "childMealId": meal["id"]}])

    # the chain is MAX_DEPTH meals deep, one more level is too much
    post_meal(api_client, unique_user, [{"itemType": "meal", "childMealId": meal["id"]}], expected=400)
    expand(api_client, unique_user, meal["id"])


def test_meal_with_too_many_entries_is_rejected(
    api_client: TestClient, unique_user: TestUser, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(meal_service, "MAX_ENTRIES", 3)
    notes = [{"itemType": "note", "note": "x"}] * 4

    post_meal(api_client, unique_user, notes[:3])
    detail = post_meal(api_client, unique_user, notes, expected=400)["detail"]
    assert "more than 3 entries" in detail["message"]


def test_meal_with_duplicate_item_ids_is_rejected(api_client: TestClient, unique_user: TestUser):
    meal = post_meal(api_client, unique_user, [{"itemType": "note", "note": "x"}])
    item_id = meal["items"][0]["id"]

    items = [{"id": item_id, "itemType": "note", "note": "a"}, {"id": item_id, "itemType": "note", "note": "b"}]
    put_meal(api_client, unique_user, meal, items, expected=422)
    assert len(get_meal(api_client, unique_user, meal["id"])["items"]) == 1


# ==================================================================================================================
# Scaling


def test_meal_expand_scaling(api_client: TestClient, unique_user: TestUser):
    ingredient_food = new_food(unique_user)
    with_servings = new_recipe(
        unique_user,
        recipe_servings=2,
        recipe_ingredient=[RecipeIngredient(food=ingredient_food, quantity=1)],
    )
    without_servings = new_recipe(unique_user)
    food = new_food(unique_user)
    unit = new_unit(unique_user)

    child = post_meal(
        api_client,
        unique_user,
        [{"itemType": "food", "foodId": str(food.id), "quantity": 100}],
        servings=2,
    )
    meal = post_meal(
        api_client,
        unique_user,
        [
            {"itemType": "recipe", "recipeId": str(with_servings.id)},
            {"itemType": "recipe", "recipeId": str(without_servings.id), "scale": 1.5},
            {"itemType": "food", "foodId": str(food.id), "unitId": str(unit.id), "quantity": 200},
            {"itemType": "note", "note": "serve warm"},
            {"itemType": "meal", "childMealId": child["id"]},
        ],
        servings=4,
    )
    item_ids = [item["id"] for item in meal["items"]]

    at_6 = expand(api_client, unique_user, meal["id"], 6)
    assert at_6["servings"] == 6
    assert [r["scale"] for r in at_6["recipes"]] == [3.0, 2.25]
    assert at_6["recipes"][0]["ingredients"][0]["quantity"] == 1  # unscaled
    assert at_6["foods"][0]["quantity"] == 300
    assert at_6["foods"][0]["unit"]["id"] == str(unit.id)
    assert at_6["notes"] == ["serve warm"]

    # the child meal runs at 4 servings, its own is 2: the food doubles
    at_4 = expand(api_client, unique_user, meal["id"])
    assert at_4["servings"] == 4
    assert [r["scale"] for r in at_4["recipes"]] == [2.0, 1.5]
    assert [f["quantity"] for f in at_4["foods"]] == [200, 200]
    assert at_4["foods"][1]["mealItemId"] == child["items"][0]["id"]
    assert at_4["recipes"][0]["mealItemId"] == item_ids[0]

    at_8 = expand(api_client, unique_user, meal["id"], 8)
    assert at_8["recipes"][1]["scale"] == 3.0

    expand(api_client, unique_user, meal["id"], 0, expected=422)


def test_meal_expand_follows_position_order(api_client: TestClient, unique_user: TestUser):
    items = [{"itemType": "food", "foodId": str(new_food(unique_user).id), "quantity": i + 1} for i in range(3)]
    meal = post_meal(api_client, unique_user, items, servings=1)
    assert [f["quantity"] for f in expand(api_client, unique_user, meal["id"])["foods"]] == [1, 2, 3]

    put_meal(api_client, unique_user, meal, list(reversed(items)), servings=1)
    assert [f["quantity"] for f in expand(api_client, unique_user, meal["id"])["foods"]] == [3, 2, 1]


def test_meal_expand_stops_at_cycle_in_data(unique_user: TestUser):
    repos = unique_user.repos
    meal = repos.household_meals.create(
        {
            "name": random_string(),
            "servings": 1,
            "group_id": unique_user.group_id,
            "household_id": unique_user.household_id,
        }
    )
    # a cycle cannot be saved through the API, so write the row directly
    session = repos.session
    session.add(MealItem(session=session, meal_id=meal.id, item_type="meal", child_meal_id=meal.id, position=0))
    session.commit()

    with pytest.raises(MealExpansionError):
        MealService(unique_user.repos).expand(meal.id)


# ==================================================================================================================
# Deleting what an item uses


def test_delete_recipe_food_and_child_meal_remove_their_items(api_client: TestClient, unique_user: TestUser):
    recipe = new_recipe(unique_user)
    food = new_food(unique_user)
    child = post_meal(api_client, unique_user)
    meal = post_meal(
        api_client,
        unique_user,
        [
            {"itemType": "note", "note": "keep me"},
            {"itemType": "recipe", "recipeId": str(recipe.id)},
            {"itemType": "food", "foodId": str(food.id)},
            {"itemType": "meal", "childMealId": child["id"]},
        ],
    )

    assert api_client.delete(api_routes.recipes_slug(recipe.slug), headers=unique_user.token).status_code == 200
    assert [i["itemType"] for i in get_meal(api_client, unique_user, meal["id"])["items"]] == ["note", "food", "meal"]

    assert api_client.delete(api_routes.foods_item_id(food.id), headers=unique_user.token).status_code == 200
    assert [i["itemType"] for i in get_meal(api_client, unique_user, meal["id"])["items"]] == ["note", "meal"]

    delete_child = api_client.delete(api_routes.households_meals_item_id(child["id"]), headers=unique_user.token)
    assert delete_child.status_code == 200
    remaining = get_meal(api_client, unique_user, meal["id"])
    assert [i["itemType"] for i in remaining["items"]] == ["note"]
    assert expand(api_client, unique_user, meal["id"])["notes"] == ["keep me"]


def test_delete_unit_keeps_the_food_item(api_client: TestClient, unique_user: TestUser):
    food = new_food(unique_user)
    unit = new_unit(unique_user)
    meal = post_meal(
        api_client,
        unique_user,
        [{"itemType": "food", "foodId": str(food.id), "unitId": str(unit.id), "quantity": 2}],
    )

    assert api_client.delete(api_routes.units_item_id(unit.id), headers=unique_user.token).status_code == 200
    item = get_meal(api_client, unique_user, meal["id"])["items"][0]
    assert item["unitId"] is None
    assert item["unit"] is None
    assert item["food"]["id"] == str(food.id)
    assert item["quantity"] == 2


def test_merge_food_and_unit_repoint_items(api_client: TestClient, unique_user: TestUser):
    from_food, to_food = new_food(unique_user), new_food(unique_user)
    from_unit, to_unit = new_unit(unique_user), new_unit(unique_user)
    meal = post_meal(
        api_client,
        unique_user,
        [{"itemType": "food", "foodId": str(from_food.id), "unitId": str(from_unit.id), "quantity": 2}],
    )

    response = api_client.put(
        api_routes.foods_merge,
        json={"fromFood": str(from_food.id), "toFood": str(to_food.id)},
        headers=unique_user.token,
    )
    assert response.status_code == 200
    response = api_client.put(
        api_routes.units_merge,
        json={"fromUnit": str(from_unit.id), "toUnit": str(to_unit.id)},
        headers=unique_user.token,
    )
    assert response.status_code == 200

    item = get_meal(api_client, unique_user, meal["id"])["items"][0]
    assert item["foodId"] == str(to_food.id)
    assert item["unitId"] == str(to_unit.id)


# ==================================================================================================================
# Other household


def test_meal_of_another_household_is_not_reachable(api_client: TestClient, unique_user: TestUser, h2_user: TestUser):
    meal = post_meal(api_client, unique_user, [{"itemType": "note", "note": "x"}])

    get_meal(api_client, h2_user, meal["id"], expected=404)
    put_meal(api_client, h2_user, meal, [], expected=404)
    expand(api_client, h2_user, meal["id"], expected=404)
    response = api_client.delete(api_routes.households_meals_item_id(meal["id"]), headers=h2_user.token)
    assert response.status_code == 404

    listing = assert_deserialize(api_client.get(api_routes.households_meals, headers=h2_user.token), 200)
    assert meal["id"] not in [m["id"] for m in listing["items"]]
    assert len(get_meal(api_client, unique_user, meal["id"])["items"]) == 1
