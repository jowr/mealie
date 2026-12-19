from datetime import datetime
from uuid import uuid4

from dateutil.tz import tzlocal
from fastapi.testclient import TestClient

from mealie.schema.household.group_shopping_list import ShoppingListOut
from mealie.schema.recipe.recipe_ingredient import RecipeIngredient
from tests.integration_tests.user_household_tests.test_group_meals import (
    expand,
    get_meal,
    new_food,
    new_recipe,
    new_unit,
    post_meal,
    put_meal,
)
from tests.integration_tests.user_household_tests.test_group_shopping_list_meals import (
    add_meal,
    get_list,
    remove_meal,
)
from tests.integration_tests.user_household_tests.test_group_shopping_list_meals import (
    new_recipe as new_recipe_with_servings,
)
from tests.utils import api_routes, assert_deserialize
from tests.utils.fixture_schemas import TestUser


def remove(ref) -> dict:
    return {"op": "remove", "referenceId": str(ref)}


def set_quantity(ref, quantity: float) -> dict:
    return {"op": "set_quantity", "referenceId": str(ref), "quantity": quantity}


def post_entry(api_client: TestClient, user: TestUser, meal_id: str, expected=201, **fields) -> dict:
    payload = {"date": datetime.now(tzlocal()).date().isoformat(), "mealId": meal_id, **fields}
    return assert_deserialize(
        api_client.post(api_routes.households_mealplans, json=payload, headers=user.token), expected
    )


def expand_for_entry(api_client: TestClient, user: TestUser, meal_id: str, entry_id: int, expected=200) -> dict:
    response = api_client.get(
        api_routes.households_meals_item_id_expanded(meal_id), params={"planEntryId": entry_id}, headers=user.token
    )
    return assert_deserialize(response, expected)


def test_meal_item_changes_are_saved_returned_and_survive_reordering(api_client: TestClient, unique_user: TestUser):
    recipe = new_recipe(unique_user, recipe_ingredient=[RecipeIngredient(food=new_food(unique_user), quantity=1)])
    ref = recipe.recipe_ingredient[0].reference_id
    lime = new_food(unique_user)
    changes = [remove(ref), {"op": "add", "foodId": str(lime.id)}]
    note_item = {"itemType": "note", "note": "bread"}

    meal = post_meal(
        api_client, unique_user, [note_item, {"itemType": "recipe", "recipeId": str(recipe.id), "changes": changes}]
    )
    recipe_item = meal["items"][1]
    assert [c["op"] for c in recipe_item["changes"]] == ["remove", "add"]
    assert recipe_item["changes"][1]["quantity"] == 1
    assert get_meal(api_client, unique_user, meal["id"])["items"][1]["changes"] == recipe_item["changes"]

    # a meal update that moves the item and changes its changes
    moved = {**recipe_item, "changes": [set_quantity(ref, 3)]}
    updated = put_meal(api_client, unique_user, meal, [moved, meal["items"][0]])
    assert updated["items"][0]["id"] == recipe_item["id"]
    assert updated["items"][0]["changes"] == [
        {
            "id": updated["items"][0]["changes"][0]["id"],
            "op": "set_quantity",
            "referenceId": str(ref),
            "foodId": None,
            "unitId": None,
            "quantity": 3,
            "note": None,
        }
    ]

    # the same item again without changes clears them
    cleared = put_meal(api_client, unique_user, updated, [{**updated["items"][0], "changes": []}])
    assert cleared["items"][0]["changes"] == []


def test_changes_on_non_recipe_item_are_dropped_and_foreign_food_is_not_found(
    api_client: TestClient, unique_user: TestUser, g2_user: TestUser
):
    change = {"op": "add", "foodId": str(new_food(unique_user).id)}
    meal = post_meal(api_client, unique_user, [{"itemType": "note", "note": "bread", "changes": [change]}])
    assert meal["items"][0]["changes"] == []

    recipe = new_recipe(unique_user)
    item = {"itemType": "recipe", "recipeId": str(recipe.id)}
    foreign_food = {"op": "add", "foodId": str(new_food(g2_user).id)}
    foreign_unit = {"op": "add", "foodId": str(new_food(unique_user).id), "unitId": str(new_unit(g2_user).id)}
    post_meal(api_client, unique_user, [{**item, "changes": [foreign_food]}], expected=404)
    post_meal(api_client, unique_user, [{**item, "changes": [foreign_unit]}], expected=404)
    mine = post_meal(api_client, unique_user)
    put_meal(api_client, unique_user, mine, [{**item, "changes": [foreign_food]}], expected=404)
    post_meal(api_client, unique_user, [{**item, "changes": [{"op": "remove"}]}], expected=422)

    # two changes with one id cannot be told apart later
    same_id = {"id": str(uuid4()), "op": "add", "foodId": str(new_food(unique_user).id)}
    post_meal(api_client, unique_user, [{**item, "changes": [same_id, same_id]}], expected=400)


def test_expanded_shows_effective_ingredients_and_stale_changes(api_client: TestClient, unique_user: TestUser):
    garlic, onion, lime = (new_food(unique_user) for _ in range(3))
    recipe = new_recipe(
        unique_user,
        recipe_ingredient=[RecipeIngredient(food=garlic, quantity=2), RecipeIngredient(food=onion, quantity=1)],
    )
    garlic_ref, onion_ref = (i.reference_id for i in recipe.recipe_ingredient)
    add = {"id": str(uuid4()), "op": "add", "foodId": str(lime.id), "quantity": 1}
    meal = post_meal(
        api_client,
        unique_user,
        [
            {
                "itemType": "recipe",
                "recipeId": str(recipe.id),
                "changes": [set_quantity(garlic_ref, 5), remove(onion_ref), add],
            }
        ],
    )

    [expanded] = expand(api_client, unique_user, meal["id"])["recipes"]
    assert [(i["food"]["id"], i["quantity"]) for i in expanded["ingredients"]] == [
        (str(garlic.id), 5),
        (str(lime.id), 1),
    ]
    assert expanded["ingredientStates"] == {str(garlic_ref): "changed", add["id"]: "added"}
    assert [i["food"]["id"] for i in expanded["removedIngredients"]] == [str(onion.id)]
    assert expanded["staleChanges"] == []

    # the garlic line leaves the recipe, so the change that addressed it is stale
    recipe.recipe_ingredient = [i for i in recipe.recipe_ingredient if i.reference_id != garlic_ref]
    unique_user.repos.recipes.update(recipe.slug, recipe)
    [expanded] = expand(api_client, unique_user, meal["id"])["recipes"]
    assert [c["referenceId"] for c in expanded["staleChanges"]] == [str(garlic_ref)]
    assert [i["food"]["id"] for i in expanded["ingredients"]] == [str(lime.id)]


def test_plan_entry_changes(api_client: TestClient, unique_user: TestUser, g2_user: TestUser):
    garlic = new_food(unique_user)
    recipe = new_recipe(unique_user, recipe_ingredient=[RecipeIngredient(food=garlic, quantity=2)])
    ref = recipe.recipe_ingredient[0].reference_id
    meal = post_meal(
        api_client,
        unique_user,
        [{"itemType": "recipe", "recipeId": str(recipe.id), "changes": [set_quantity(ref, 4)]}],
    )
    item_id = meal["items"][0]["id"]

    entry = post_entry(
        api_client, unique_user, meal["id"], mealServings=2, mealChanges={item_id: [set_quantity(ref, 6)]}
    )
    assert entry["mealChanges"][item_id][0]["quantity"] == 6
    assert (
        assert_deserialize(
            api_client.get(api_routes.households_mealplans_item_id(entry["id"]), headers=unique_user.token), 200
        )["mealChanges"]
        == entry["mealChanges"]
    )

    # the meal's changes, then the day's, at the entry's servings
    [expanded] = expand_for_entry(api_client, unique_user, meal["id"], entry["id"])["recipes"]
    assert expanded["ingredients"][0]["quantity"] == 6
    assert expanded["ingredientStates"] == {str(ref): "changed"}
    assert expand_for_entry(api_client, unique_user, meal["id"], entry["id"])["servings"] == 2
    assert expand(api_client, unique_user, meal["id"])["recipes"][0]["ingredients"][0]["quantity"] == 4

    # keys that are not items of the meal are rejected
    post_entry(api_client, unique_user, meal["id"], expected=422, mealChanges={str(uuid4()): [remove(ref)]})
    other_meal = post_meal(api_client, unique_user, [{"itemType": "recipe", "recipeId": str(recipe.id)}])
    post_entry(
        api_client, unique_user, meal["id"], expected=422, mealChanges={other_meal["items"][0]["id"]: [remove(ref)]}
    )

    # a food of another group inside the changes is rejected
    foreign_food = {"op": "add", "foodId": str(new_food(g2_user).id)}
    post_entry(api_client, unique_user, meal["id"], expected=404, mealChanges={item_id: [foreign_food]})

    # changes without a meal are dropped
    plain = assert_deserialize(
        api_client.post(
            api_routes.households_mealplans,
            json={"date": "2026-01-01", "title": "out", "mealChanges": {item_id: [remove(ref)]}},
            headers=unique_user.token,
        ),
        201,
    )
    assert plain["mealChanges"] is None

    # an entry of another meal is not found
    other_entry = post_entry(api_client, unique_user, other_meal["id"])
    expand_for_entry(api_client, unique_user, meal["id"], other_entry["id"], expected=404)


def test_put_of_a_plan_entry_replaces_the_changes(api_client: TestClient, unique_user: TestUser):
    recipe = new_recipe(unique_user, recipe_ingredient=[RecipeIngredient(food=new_food(unique_user), quantity=1)])
    ref = recipe.recipe_ingredient[0].reference_id
    meal = post_meal(api_client, unique_user, [{"itemType": "recipe", "recipeId": str(recipe.id)}])
    item_id = meal["items"][0]["id"]
    entry = post_entry(api_client, unique_user, meal["id"], mealChanges={item_id: [remove(ref)]})
    assert list(entry["mealChanges"]) == [item_id]

    # like every other field, a PUT without mealChanges clears them
    url = api_routes.households_mealplans_item_id(entry["id"])
    without = {k: v for k, v in entry.items() if k != "mealChanges"}
    assert assert_deserialize(api_client.put(url, json=without, headers=unique_user.token), 200)["mealChanges"] is None
    assert expand_for_entry(api_client, unique_user, meal["id"], entry["id"])["recipes"][0]["ingredients"] != []


def test_day_changes_for_a_removed_meal_item_are_reported(api_client: TestClient, unique_user: TestUser):
    recipe = new_recipe(unique_user, recipe_ingredient=[RecipeIngredient(food=new_food(unique_user), quantity=1)])
    ref = recipe.recipe_ingredient[0].reference_id
    item = {"itemType": "recipe", "recipeId": str(recipe.id)}
    meal = post_meal(api_client, unique_user, [item])
    gone_id = meal["items"][0]["id"]
    entry = post_entry(api_client, unique_user, meal["id"], mealChanges={gone_id: [remove(ref)]})
    assert expand_for_entry(api_client, unique_user, meal["id"], entry["id"])["unmatchedChangeItemIds"] == []

    # the update gives the recipe a new item id, so the day's changes address an item that is gone
    updated = put_meal(api_client, unique_user, meal, [item])
    assert updated["items"][0]["id"] != gone_id
    expanded = expand_for_entry(api_client, unique_user, meal["id"], entry["id"])
    assert expanded["unmatchedChangeItemIds"] == [gone_id]
    assert expanded["recipes"][0]["ingredients"] != []


def test_child_meal_item_can_be_changed_from_the_parent_entry(api_client: TestClient, unique_user: TestUser):
    food = new_food(unique_user)
    recipe = new_recipe(unique_user, recipe_ingredient=[RecipeIngredient(food=food, quantity=2)])
    ref = recipe.recipe_ingredient[0].reference_id
    child = post_meal(api_client, unique_user, [{"itemType": "recipe", "recipeId": str(recipe.id)}])
    parent = post_meal(api_client, unique_user, [{"itemType": "meal", "childMealId": child["id"]}])

    entry = post_entry(api_client, unique_user, parent["id"], mealChanges={child["items"][0]["id"]: [remove(ref)]})
    [expanded] = expand_for_entry(api_client, unique_user, parent["id"], entry["id"])["recipes"]
    assert expanded["ingredients"] == []


def test_shopping_list_follows_meal_and_day_changes(
    api_client: TestClient, unique_user: TestUser, shopping_lists: list[ShoppingListOut]
):
    garlic, onion, cream, coconut, lime = (new_food(unique_user) for _ in range(5))
    clove, gram = new_unit(unique_user), new_unit(unique_user)
    recipe = new_recipe_with_servings(
        unique_user,
        [
            RecipeIngredient(food=garlic, unit=clove, quantity=2),
            RecipeIngredient(food=onion, quantity=1),
            RecipeIngredient(food=cream, unit=gram, quantity=200),
        ],
    )
    garlic_ref, onion_ref, cream_ref = (i.reference_id for i in recipe.recipe_ingredient)
    lime_change = {"id": str(uuid4()), "op": "add", "foodId": str(lime.id), "quantity": 1}
    meal = post_meal(
        api_client,
        unique_user,
        [
            {
                "itemType": "recipe",
                "recipeId": str(recipe.id),
                "changes": [
                    remove(onion_ref),
                    set_quantity(garlic_ref, 4),
                    {"op": "replace", "referenceId": str(cream_ref), "foodId": str(coconut.id)},
                    lime_change,
                ],
            }
        ],
    )
    scale = expand(api_client, unique_user, meal["id"])["recipes"][0]["scale"]

    def on_list(shopping_list: dict) -> dict:
        return {(i["foodId"], i["unitId"]): i["quantity"] for i in shopping_list["listItems"]}

    plain = add_meal(api_client, unique_user, shopping_lists[0].id, meal["id"])
    assert on_list(plain) == {
        (str(garlic.id), str(clove.id)): 4 * scale,
        (str(coconut.id), str(gram.id)): 200 * scale,
        (str(lime.id), None): 1 * scale,
    }

    entry = post_entry(
        api_client,
        unique_user,
        meal["id"],
        mealChanges={meal["items"][0]["id"]: [remove(lime_change["id"]), set_quantity(garlic_ref, 6)]},
    )
    planned = add_meal(api_client, unique_user, shopping_lists[1].id, meal["id"], planEntryId=entry["id"])
    assert on_list(planned) == {
        (str(garlic.id), str(clove.id)): 6 * scale,
        (str(coconut.id), str(gram.id)): 200 * scale,
    }

    for shopping_list, added in ((shopping_lists[0], plain), (shopping_lists[1], planned)):
        remove_meal(api_client, unique_user, shopping_list.id, added["mealReferences"][0]["id"])
        assert get_list(api_client, unique_user, shopping_list.id)["listItems"] == []
