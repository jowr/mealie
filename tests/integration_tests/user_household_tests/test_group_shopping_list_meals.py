from datetime import datetime
from uuid import UUID, uuid4

import pytest
from dateutil.tz import tzlocal
from fastapi.testclient import TestClient

from mealie.schema.household.group_shopping_list import ShoppingListAddRecipeParamsBulk, ShoppingListOut
from mealie.schema.recipe.recipe import RecipeDraft, RecipeOut
from mealie.schema.recipe.recipe_food_unit_conversion import FoodUnitConversionSave
from mealie.schema.recipe.recipe_ingredient import IngredientFoodSave, IngredientUnitSave, RecipeIngredient
from mealie.services.household_services import meal_service
from tests import utils
from tests.utils import api_routes, assert_deserialize
from tests.utils.factories import random_string
from tests.utils.fixture_schemas import TestUser


def new_food(user: TestUser, **kwargs):
    return user.repos.ingredient_foods.create(
        IngredientFoodSave(name=random_string(), group_id=user.group_id, **kwargs)
    )


def new_unit(user: TestUser, **kwargs):
    return user.repos.ingredient_units.create(
        IngredientUnitSave(name=random_string(), group_id=user.group_id, **kwargs)
    )


def new_recipe(user: TestUser, ingredients: list[RecipeIngredient], recipe_servings: float = 2) -> RecipeOut:
    return user.repos.recipes.create(
        RecipeDraft(
            user_id=user.user_id,
            group_id=UUID(user.group_id),
            name=random_string(),
            recipe_servings=recipe_servings,
            recipe_ingredient=ingredients,
        )
    )


def post_meal(api_client: TestClient, user: TestUser, items: list[dict], servings: float = 4) -> dict:
    payload = {"name": random_string(), "servings": servings, "items": items}
    return assert_deserialize(api_client.post(api_routes.households_meals, json=payload, headers=user.token), 201)


def recipe_item(recipe: RecipeOut, scale: float = 1) -> dict:
    return {"itemType": "recipe", "recipeId": str(recipe.id), "scale": scale}


def add_meal(api_client: TestClient, user: TestUser, list_id, meal_id: str, expected: int = 200, **fields) -> dict:
    response = api_client.post(
        api_routes.households_shopping_lists_item_id_meal(list_id),
        json={"mealId": meal_id, **fields},
        headers=user.token,
    )
    return assert_deserialize(response, expected)


def remove_meal(api_client: TestClient, user: TestUser, list_id, reference_id, expected: int = 200) -> dict:
    response = api_client.post(
        api_routes.households_shopping_lists_item_id_meal_reference_id_delete(list_id, reference_id),
        headers=user.token,
    )
    return assert_deserialize(response, expected)


def add_recipe(api_client: TestClient, user: TestUser, list_id, recipe: RecipeOut, increment: float = 1) -> dict:
    data = [ShoppingListAddRecipeParamsBulk(recipe_id=recipe.id, recipe_increment_quantity=increment).model_dump()]
    response = api_client.post(
        api_routes.households_shopping_lists_item_id_recipe(list_id), json=utils.jsonify(data), headers=user.token
    )
    return assert_deserialize(response, 200)


def get_list(api_client: TestClient, user: TestUser, list_id, expected: int = 200) -> dict:
    response = api_client.get(api_routes.households_shopping_lists_item_id(list_id), headers=user.token)
    return assert_deserialize(response, expected)


def create_items(api_client: TestClient, user: TestUser, items: list[dict]) -> None:
    response = api_client.post(api_routes.households_shopping_items_create_bulk, json=items, headers=user.token)
    assert response.status_code == 201


def quantities(shopping_list: dict) -> list[tuple]:
    """The (food, unit, quantity) of every item, in a fixed order"""
    rows = [(i["foodId"], i["unitId"], pytest.approx(i["quantity"])) for i in shopping_list["listItems"]]
    return sorted(rows, key=lambda row: (str(row[0]), str(row[1])))


def piece_food(user: TestUser):
    """A food where one piece is 150 gram, with gram as its shopping unit, and the gram unit"""
    gram = new_unit(user, standard_quantity=1, standard_unit="gram")
    food = new_food(user, shopping_unit_id=gram.id)
    user.repos.food_unit_conversions.create(
        FoodUnitConversionSave(
            food_id=food.id, unit_id=None, standard_quantity=150, standard_unit="gram", group_id=user.group_id
        )
    )
    return food, gram


def test_add_meal_equals_adding_its_parts(
    api_client: TestClient, unique_user: TestUser, shopping_lists: list[ShoppingListOut]
):
    meal_list, parts_list = shopping_lists[:2]
    shared, only_first, only_second, loose = (new_food(unique_user) for _ in range(4))
    unit, loose_unit = new_unit(unique_user), new_unit(unique_user)

    first = new_recipe(
        unique_user,
        [
            RecipeIngredient(food=shared, unit=unit, quantity=100),
            RecipeIngredient(food=only_first, unit=None, quantity=1),
        ],
    )
    second = new_recipe(
        unique_user,
        [
            RecipeIngredient(food=shared, unit=unit, quantity=50),
            RecipeIngredient(food=only_second, unit=unit, quantity=3),
        ],
    )
    meal = post_meal(
        api_client,
        unique_user,
        [
            recipe_item(first),
            recipe_item(second),
            {"itemType": "food", "foodId": str(loose.id), "unitId": str(loose_unit.id), "quantity": 300},
            {"itemType": "note", "note": "bring bread"},
        ],
    )

    on_meal_list = add_meal(api_client, unique_user, meal_list.id, meal["id"])

    # the recipes are written for 2 servings and the meal for 4, so both go in at scale 2
    add_recipe(api_client, unique_user, parts_list.id, first, increment=2)
    add_recipe(api_client, unique_user, parts_list.id, second, increment=2)
    create_items(
        api_client,
        unique_user,
        [
            {
                "shoppingListId": str(parts_list.id),
                "foodId": str(loose.id),
                "unitId": str(loose_unit.id),
                "quantity": 300,
            }
        ],
    )
    on_parts_list = get_list(api_client, unique_user, parts_list.id)

    assert len(on_meal_list["listItems"]) == 4
    assert quantities(on_meal_list) == quantities(on_parts_list)
    assert not any(item["note"] == "bring bread" for item in on_meal_list["listItems"])

    [reference] = on_meal_list["mealReferences"]
    assert reference["mealId"] == meal["id"]
    assert reference["mealName"] == meal["name"]
    assert reference["servings"] == 4
    recipe_refs = {ref["recipeId"]: ref["recipeQuantity"] for ref in on_meal_list["recipeReferences"]}
    assert recipe_refs == {str(first.id): 2, str(second.id): 2}


def test_add_meal_servings(api_client: TestClient, unique_user: TestUser, shopping_lists: list[ShoppingListOut]):
    food, loose = new_food(unique_user), new_food(unique_user)
    recipe = new_recipe(unique_user, [RecipeIngredient(food=food, quantity=100)])
    meal = post_meal(
        api_client,
        unique_user,
        [recipe_item(recipe), {"itemType": "food", "foodId": str(loose.id), "quantity": 10}],
    )

    def amounts(shopping_list: dict) -> dict:
        return {i["foodId"]: i["quantity"] for i in shopping_list["listItems"]}

    # the meal's own servings: recipe scale 4 / 2 = 2, the food as written
    own = add_meal(api_client, unique_user, shopping_lists[0].id, meal["id"])
    assert amounts(own) == {str(food.id): 200, str(loose.id): 10}

    doubled = add_meal(api_client, unique_user, shopping_lists[1].id, meal["id"], servings=8)
    assert amounts(doubled) == {str(food.id): 400, str(loose.id): 20}
    assert doubled["mealReferences"][0]["servings"] == 8

    # the plan entry's servings are used when none are given
    entry = assert_deserialize(
        api_client.post(
            api_routes.households_mealplans,
            json={"date": datetime.now(tzlocal()).date().isoformat(), "mealId": meal["id"], "mealServings": 2},
            headers=unique_user.token,
        ),
        201,
    )
    planned = add_meal(api_client, unique_user, shopping_lists[2].id, meal["id"], planEntryId=entry["id"])
    assert amounts(planned) == {str(food.id): 100, str(loose.id): 5}
    assert planned["mealReferences"][0]["servings"] == 2

    # an explicit number still wins over the entry
    explicit = add_meal(api_client, unique_user, shopping_lists[2].id, meal["id"], planEntryId=entry["id"], servings=4)
    assert explicit["mealReferences"][1]["servings"] == 4


def test_add_meal_with_plan_entry_of_another_meal_is_not_found(
    api_client: TestClient, unique_user: TestUser, shopping_list: ShoppingListOut
):
    meal, other_meal = post_meal(api_client, unique_user, []), post_meal(api_client, unique_user, [])
    entry = assert_deserialize(
        api_client.post(
            api_routes.households_mealplans,
            json={"date": datetime.now(tzlocal()).date().isoformat(), "mealId": other_meal["id"]},
            headers=unique_user.token,
        ),
        201,
    )

    add_meal(api_client, unique_user, shopping_list.id, meal["id"], expected=404, planEntryId=entry["id"])
    add_meal(api_client, unique_user, shopping_list.id, meal["id"], expected=404, planEntryId=entry["id"] + 1000)
    add_meal(api_client, unique_user, shopping_list.id, str(uuid4()), expected=404)
    assert get_list(api_client, unique_user, shopping_list.id)["mealReferences"] == []


def test_remove_meal_restores_item_merged_through_a_piece_conversion(
    api_client: TestClient, unique_user: TestUser, shopping_list: ShoppingListOut
):
    food, gram = piece_food(unique_user)
    recipe = new_recipe(unique_user, [RecipeIngredient(food=food, unit=None, quantity=2)], recipe_servings=4)
    meal = post_meal(api_client, unique_user, [recipe_item(recipe)])
    create_items(
        api_client,
        unique_user,
        [
            {
                "shoppingListId": str(shopping_list.id),
                "foodId": str(food.id),
                "unitId": str(gram.id),
                "quantity": 100,
            }
        ],
    )

    merged = add_meal(api_client, unique_user, shopping_list.id, meal["id"])
    assert quantities(merged) == [(str(food.id), str(gram.id), 400)]
    assert len(merged["recipeReferences"]) == 1

    restored = remove_meal(api_client, unique_user, shopping_list.id, merged["mealReferences"][0]["id"])
    assert quantities(restored) == [(str(food.id), str(gram.id), 100)]
    assert restored["mealReferences"] == []
    assert restored["recipeReferences"] == []
    assert restored["listItems"][0]["recipeReferences"] == []


def test_add_meal_twice_and_remove_one(api_client: TestClient, unique_user: TestUser, shopping_list: ShoppingListOut):
    food, gram = piece_food(unique_user)
    recipe = new_recipe(unique_user, [RecipeIngredient(food=food, unit=None, quantity=2)], recipe_servings=4)
    meal = post_meal(api_client, unique_user, [recipe_item(recipe)])

    add_meal(api_client, unique_user, shopping_list.id, meal["id"])
    twice = add_meal(api_client, unique_user, shopping_list.id, meal["id"])
    assert quantities(twice) == [(str(food.id), str(gram.id), 600)]
    assert len(twice["mealReferences"]) == 2

    once = remove_meal(api_client, unique_user, shopping_list.id, twice["mealReferences"][0]["id"])
    assert quantities(once) == [(str(food.id), str(gram.id), 300)]
    assert len(once["mealReferences"]) == 1
    assert once["recipeReferences"][0]["recipeQuantity"] == pytest.approx(1)
    assert once["listItems"][0]["recipeReferences"][0]["recipeScale"] == pytest.approx(1)

    none = remove_meal(api_client, unique_user, shopping_list.id, once["mealReferences"][0]["id"])
    assert none["listItems"] == []
    assert none["recipeReferences"] == []


def test_remove_meal_keeps_the_share_of_a_recipe_added_separately(
    api_client: TestClient, unique_user: TestUser, shopping_list: ShoppingListOut
):
    food, unit = new_food(unique_user), new_unit(unique_user)
    recipe = new_recipe(unique_user, [RecipeIngredient(food=food, unit=unit, quantity=100)])
    meal = post_meal(api_client, unique_user, [recipe_item(recipe)])

    add_recipe(api_client, unique_user, shopping_list.id, recipe)
    merged = add_meal(api_client, unique_user, shopping_list.id, meal["id"])
    assert quantities(merged) == [(str(food.id), str(unit.id), 300)]

    restored = remove_meal(api_client, unique_user, shopping_list.id, merged["mealReferences"][0]["id"])
    assert quantities(restored) == [(str(food.id), str(unit.id), 100)]
    assert restored["listItems"][0]["recipeReferences"][0]["recipeScale"] == pytest.approx(1)
    assert restored["recipeReferences"][0]["recipeQuantity"] == pytest.approx(1)


def test_remove_meal_skips_checked_items(api_client: TestClient, unique_user: TestUser, shopping_list: ShoppingListOut):
    checked_food, other_food = new_food(unique_user), new_food(unique_user)
    meal = post_meal(
        api_client,
        unique_user,
        [
            {"itemType": "food", "foodId": str(checked_food.id), "quantity": 2},
            {"itemType": "food", "foodId": str(other_food.id), "quantity": 3},
        ],
    )
    added = add_meal(api_client, unique_user, shopping_list.id, meal["id"])

    checked_item = next(i for i in added["listItems"] if i["foodId"] == str(checked_food.id))
    response = api_client.put(
        api_routes.households_shopping_items_item_id(checked_item["id"]),
        json={**checked_item, "checked": True},
        headers=unique_user.token,
    )
    assert response.status_code == 200

    removed = remove_meal(api_client, unique_user, shopping_list.id, added["mealReferences"][0]["id"])
    assert [(i["foodId"], i["checked"], i["quantity"]) for i in removed["listItems"]] == [
        (str(checked_food.id), True, 2)
    ]
    assert removed["mealReferences"] == []


def test_meal_routes_do_not_reach_other_households(
    api_client: TestClient, unique_user: TestUser, h2_user: TestUser, shopping_list: ShoppingListOut
):
    meal = post_meal(api_client, unique_user, [])
    other_meal = post_meal(api_client, h2_user, [])
    added = add_meal(api_client, unique_user, shopping_list.id, meal["id"])
    reference_id = added["mealReferences"][0]["id"]

    add_meal(api_client, h2_user, shopping_list.id, other_meal["id"], expected=404)
    remove_meal(api_client, h2_user, shopping_list.id, reference_id, expected=404)
    # a meal of another household cannot be put on one's own list either
    own_list = assert_deserialize(
        api_client.post(api_routes.households_shopping_lists, json={"name": "own"}, headers=h2_user.token), 201
    )
    add_meal(api_client, h2_user, own_list["id"], meal["id"], expected=404)

    remove_meal(api_client, unique_user, shopping_list.id, str(uuid4()), expected=404)
    assert len(get_list(api_client, unique_user, shopping_list.id)["mealReferences"]) == 1


def test_deleted_meal_leaves_a_reference_that_can_be_removed(
    api_client: TestClient, unique_user: TestUser, shopping_list: ShoppingListOut
):
    food = new_food(unique_user)
    recipe = new_recipe(unique_user, [RecipeIngredient(food=food, quantity=100)])
    meal = post_meal(api_client, unique_user, [recipe_item(recipe)])
    added = add_meal(api_client, unique_user, shopping_list.id, meal["id"])
    assert len(added["listItems"]) == 1

    response = api_client.delete(api_routes.households_meals_item_id(meal["id"]), headers=unique_user.token)
    assert response.status_code == 200

    [reference] = get_list(api_client, unique_user, shopping_list.id)["mealReferences"]
    assert reference["mealId"] is None
    assert reference["mealName"] == meal["name"]

    removed = remove_meal(api_client, unique_user, shopping_list.id, reference["id"])
    assert removed["listItems"] == []
    assert removed["mealReferences"] == []
    assert removed["recipeReferences"] == []


def test_ordinary_list_updates_keep_the_meal_references(
    api_client: TestClient, unique_user: TestUser, shopping_list: ShoppingListOut
):
    food = new_food(unique_user)
    recipe = new_recipe(unique_user, [RecipeIngredient(food=food, quantity=100)])
    meal = post_meal(api_client, unique_user, [recipe_item(recipe)])
    added = add_meal(api_client, unique_user, shopping_list.id, meal["id"])
    reference_ids = [ref["id"] for ref in added["mealReferences"]]
    assert len(reference_ids) == 1

    # PUT of the list, with and without the references in the body
    payload = {
        "name": random_string(),
        "id": str(shopping_list.id),
        "groupId": str(shopping_list.group_id),
        "householdId": str(shopping_list.household_id),
        "userId": str(shopping_list.user_id),
        "listItems": [],
    }
    for body in (payload, {**payload, "mealReferences": added["mealReferences"] + added["mealReferences"]}):
        response = api_client.put(
            api_routes.households_shopping_lists_item_id(shopping_list.id), json=body, headers=unique_user.token
        )
        updated = assert_deserialize(response, 200)
        assert [ref["id"] for ref in updated["mealReferences"]] == reference_ids

    # the service updates the list itself when a recipe is added
    after_recipe = add_recipe(api_client, unique_user, shopping_list.id, recipe)
    assert [ref["id"] for ref in after_recipe["mealReferences"]] == reference_ids

    # and the meal can still be taken off afterwards
    removed = remove_meal(api_client, unique_user, shopping_list.id, reference_ids[0])
    assert removed["mealReferences"] == []


def test_add_meal_skips_foods_on_hand(api_client: TestClient, unique_user: TestUser, shopping_list: ShoppingListOut):
    household = unique_user.repos.households.get_by_slug_or_id(unique_user.household_id)
    assert household
    on_hand_recipe_food = new_food(unique_user, households_with_ingredient_food=[household.slug])
    on_hand_loose_food = new_food(unique_user, households_with_ingredient_food=[household.slug])
    other_food = new_food(unique_user)

    recipe = new_recipe(
        unique_user,
        [RecipeIngredient(food=on_hand_recipe_food, quantity=1), RecipeIngredient(food=other_food, quantity=1)],
    )
    meal = post_meal(
        api_client,
        unique_user,
        [recipe_item(recipe), {"itemType": "food", "foodId": str(on_hand_loose_food.id), "quantity": 1}],
    )

    added = add_meal(api_client, unique_user, shopping_list.id, meal["id"])
    assert [i["foodId"] for i in added["listItems"]] == [str(other_food.id)]

    removed = remove_meal(api_client, unique_user, shopping_list.id, added["mealReferences"][0]["id"])
    assert removed["listItems"] == []


def test_remove_meal_drops_list_reference_of_recipe_whose_item_is_gone(
    api_client: TestClient, unique_user: TestUser, shopping_list: ShoppingListOut
):
    food, unit = new_food(unique_user), new_unit(unique_user)
    recipe = new_recipe(unique_user, [RecipeIngredient(food=food, unit=unit, quantity=100)])
    meal = post_meal(api_client, unique_user, [recipe_item(recipe)])

    add_recipe(api_client, unique_user, shopping_list.id, recipe)
    merged = add_meal(api_client, unique_user, shopping_list.id, meal["id"])

    # the item is edited by hand to less than the meal put on it, so removing the meal deletes it
    item = merged["listItems"][0]
    item["quantity"] = 50
    response = api_client.put(
        api_routes.households_shopping_items_item_id(item["id"]), json=item, headers=unique_user.token
    )
    assert response.status_code == 200

    emptied = remove_meal(api_client, unique_user, shopping_list.id, merged["mealReferences"][0]["id"])
    assert emptied["listItems"] == []
    assert emptied["recipeReferences"] == []


def test_merge_food_and_unit_keeps_meal_removable(
    api_client: TestClient, unique_user: TestUser, shopping_list: ShoppingListOut
):
    from_food, to_food = new_food(unique_user), new_food(unique_user)
    from_unit, to_unit = new_unit(unique_user), new_unit(unique_user)
    meal = post_meal(
        api_client,
        unique_user,
        [{"itemType": "food", "foodId": str(from_food.id), "unitId": str(from_unit.id), "quantity": 2}],
    )
    added = add_meal(api_client, unique_user, shopping_list.id, meal["id"])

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

    emptied = remove_meal(api_client, unique_user, shopping_list.id, added["mealReferences"][0]["id"])
    assert emptied["listItems"] == []


def test_add_meal_with_plan_entry_of_another_household_is_not_found(
    api_client: TestClient, unique_user: TestUser, h2_user: TestUser, shopping_list: ShoppingListOut
):
    meal = post_meal(api_client, unique_user, [])
    other_meal = post_meal(api_client, h2_user, [])
    entry = assert_deserialize(
        api_client.post(
            api_routes.households_mealplans,
            json={"date": datetime.now(tzlocal()).date().isoformat(), "mealId": other_meal["id"]},
            headers=h2_user.token,
        ),
        201,
    )

    add_meal(api_client, unique_user, shopping_list.id, meal["id"], expected=404, planEntryId=entry["id"])
    assert get_list(api_client, unique_user, shopping_list.id)["mealReferences"] == []


def test_meal_with_the_same_recipe_twice_is_added_and_removed(
    api_client: TestClient, unique_user: TestUser, shopping_list: ShoppingListOut
):
    food, unit = new_food(unique_user), new_unit(unique_user)
    recipe = new_recipe(unique_user, [RecipeIngredient(food=food, unit=unit, quantity=100)])
    meal = post_meal(api_client, unique_user, [recipe_item(recipe), recipe_item(recipe, scale=0.5)])

    added = add_meal(api_client, unique_user, shopping_list.id, meal["id"])
    assert quantities(added) == [(str(food.id), str(unit.id), 300)]  # scales 2 and 1

    emptied = remove_meal(api_client, unique_user, shopping_list.id, added["mealReferences"][0]["id"])
    assert emptied["listItems"] == []
    assert emptied["recipeReferences"] == []


def test_meal_with_a_sub_recipe_is_added_and_removed(
    api_client: TestClient, unique_user: TestUser, shopping_list: ShoppingListOut
):
    food, sub_food = new_food(unique_user), new_food(unique_user)
    sub_recipe = new_recipe(unique_user, [RecipeIngredient(food=sub_food, quantity=3)])
    recipe = new_recipe(
        unique_user,
        [RecipeIngredient(food=food, quantity=1), RecipeIngredient(note="sub", referenced_recipe=sub_recipe)],
    )
    meal = post_meal(api_client, unique_user, [recipe_item(recipe)])

    added = add_meal(api_client, unique_user, shopping_list.id, meal["id"])
    assert len(added["listItems"]) == 2

    emptied = remove_meal(api_client, unique_user, shopping_list.id, added["mealReferences"][0]["id"])
    assert emptied["listItems"] == []
    assert emptied["recipeReferences"] == []


def test_add_meal_that_cannot_be_expanded_is_a_bad_request(
    api_client: TestClient, unique_user: TestUser, shopping_list: ShoppingListOut, monkeypatch: pytest.MonkeyPatch
):
    meal = post_meal(api_client, unique_user, [{"itemType": "note", "note": "x"}])
    monkeypatch.setattr(meal_service, "MAX_ENTRIES", 0)

    add_meal(api_client, unique_user, shopping_list.id, meal["id"], expected=400)
