from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient

from mealie.schema.recipe.recipe_ingredient import IngredientFoodCreate
from tests import utils
from tests.utils import api_routes
from tests.utils.factories import random_string
from tests.utils.fixture_schemas import TestUser


@pytest.fixture(scope="function")
def food(api_client: TestClient, unique_user: TestUser) -> Generator[dict]:
    data = IngredientFoodCreate(
        name=random_string(10),
        description=random_string(10),
    ).model_dump(by_alias=True)

    response = api_client.post(api_routes.foods, json=data, headers=unique_user.token)

    assert response.status_code == 201

    yield response.json()

    response = api_client.delete(api_routes.foods_item_id(response.json()["id"]), headers=unique_user.token)


def test_create_food(api_client: TestClient, unique_user: TestUser):
    data = IngredientFoodCreate(
        name=random_string(10),
        description=random_string(10),
    ).model_dump(by_alias=True)

    response = api_client.post(api_routes.foods, json=data, headers=unique_user.token)
    assert response.status_code == 201


def test_read_food(api_client: TestClient, food: dict, unique_user: TestUser):
    response = api_client.get(api_routes.foods_item_id(food["id"]), headers=unique_user.token)
    assert response.status_code == 200

    as_json = response.json()

    assert as_json["id"] == food["id"]
    assert as_json["name"] == food["name"]
    assert as_json["description"] == food["description"]


def test_update_food(api_client: TestClient, food: dict, unique_user: TestUser):
    update_data = {
        "id": food["id"],
        "name": random_string(10),
        "description": random_string(10),
    }
    response = api_client.put(
        api_routes.foods_item_id(food["id"]),
        json=update_data,
        headers=unique_user.token,
    )
    assert response.status_code == 200
    as_json = response.json()

    assert as_json["id"] == food["id"]
    assert as_json["name"] == update_data["name"]
    assert as_json["description"] == update_data["description"]


def test_delete_food(api_client: TestClient, food: dict, unique_user: TestUser):
    id = food["id"]

    response = api_client.delete(api_routes.foods_item_id(id), headers=unique_user.token)

    assert response.status_code == 200

    response = api_client.get(api_routes.foods_item_id(id), headers=unique_user.token)
    assert response.status_code == 404


def test_food_extras(
    api_client: TestClient,
    unique_user: TestUser,
):
    key_str_1 = random_string()
    val_str_1 = random_string()

    key_str_2 = random_string()
    val_str_2 = random_string()

    # create a food with extras
    new_food_data: dict = {"name": random_string()}
    new_food_data["extras"] = {key_str_1: val_str_1}

    response = api_client.post(api_routes.foods, json=new_food_data, headers=unique_user.token)
    food_as_json = utils.assert_deserialize(response, 201)

    # make sure the extra persists
    extras = food_as_json["extras"]
    assert key_str_1 in extras
    assert extras[key_str_1] == val_str_1

    # add more extras to the food
    food_as_json["extras"][key_str_2] = val_str_2

    response = api_client.put(
        api_routes.foods_item_id(food_as_json["id"]),
        json=food_as_json,
        headers=unique_user.token,
    )
    food_as_json = utils.assert_deserialize(response, 200)

    # make sure both the new extra and original extra persist
    extras = food_as_json["extras"]
    assert key_str_1 in extras
    assert key_str_2 in extras
    assert extras[key_str_1] == val_str_1
    assert extras[key_str_2] == val_str_2


def create_unit(api_client: TestClient, user: TestUser) -> dict:
    response = api_client.post(api_routes.units, json={"name": random_string()}, headers=user.token)
    assert response.status_code == 201
    return response.json()


def test_set_and_clear_shopping_unit(api_client: TestClient, unique_user: TestUser, food: dict):
    unit = create_unit(api_client, unique_user)
    url = api_routes.foods_item_id(food["id"])

    response = api_client.put(url, json={"name": food["name"], "shoppingUnitId": unit["id"]}, headers=unique_user.token)
    assert response.status_code == 200
    assert response.json()["shoppingUnitId"] == unit["id"]
    assert api_client.get(url, headers=unique_user.token).json()["shoppingUnitId"] == unit["id"]

    # a client that does not send the field keeps it
    response = api_client.put(url, json={"name": random_string()}, headers=unique_user.token)
    assert response.json()["shoppingUnitId"] == unit["id"]

    response = api_client.put(url, json={"name": food["name"], "shoppingUnitId": None}, headers=unique_user.token)
    assert response.status_code == 200
    assert response.json()["shoppingUnitId"] is None


def test_shopping_unit_of_another_group_is_rejected(
    api_client: TestClient, unique_user: TestUser, unique_user_fn_scoped: TestUser, food: dict
):
    other_unit = create_unit(api_client, unique_user_fn_scoped)
    data = {"name": random_string(), "shoppingUnitId": other_unit["id"]}

    response = api_client.post(api_routes.foods, json=data, headers=unique_user.token)
    assert response.status_code == 404

    response = api_client.put(api_routes.foods_item_id(food["id"]), json=data, headers=unique_user.token)
    assert response.status_code == 404


def test_deleting_shopping_unit_leaves_food_usable(
    api_client: TestClient, unique_user: TestUser, food: dict, shopping_list
):
    unit = create_unit(api_client, unique_user)
    url = api_routes.foods_item_id(food["id"])
    api_client.put(url, json={"name": food["name"], "shoppingUnitId": unit["id"]}, headers=unique_user.token)

    assert api_client.delete(api_routes.units_item_id(unit["id"]), headers=unique_user.token).status_code == 200
    stored = api_client.get(url, headers=unique_user.token).json()
    assert stored["shoppingUnitId"] is None
    assert api_client.put(url, json=stored, headers=unique_user.token).status_code == 200

    item = {"shoppingListId": str(shopping_list.id), "foodId": food["id"], "quantity": 1}
    response = api_client.post(api_routes.households_shopping_items_create_bulk, json=[item], headers=unique_user.token)
    assert response.status_code == 201
    assert len(response.json()["createdItems"]) == 1


def test_merging_unit_repoints_shopping_unit_of_food(api_client: TestClient, unique_user: TestUser, food: dict):
    from_unit = create_unit(api_client, unique_user)
    to_unit = create_unit(api_client, unique_user)
    url = api_routes.foods_item_id(food["id"])
    api_client.put(url, json={"name": food["name"], "shoppingUnitId": from_unit["id"]}, headers=unique_user.token)

    response = api_client.put(
        api_routes.units_merge,
        json={"fromUnit": from_unit["id"], "toUnit": to_unit["id"]},
        headers=unique_user.token,
    )
    assert response.status_code == 200
    assert api_client.get(url, headers=unique_user.token).json()["shoppingUnitId"] == to_unit["id"]
