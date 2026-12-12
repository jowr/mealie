import pytest
from fastapi.testclient import TestClient

from tests.utils import api_routes
from tests.utils.factories import random_string
from tests.utils.fixture_schemas import TestUser


def create_food(api_client: TestClient, user: TestUser) -> dict:
    response = api_client.post(api_routes.foods, json={"name": random_string()}, headers=user.token)
    assert response.status_code == 201
    return response.json()


def create_unit(api_client: TestClient, user: TestUser) -> dict:
    response = api_client.post(api_routes.units, json={"name": random_string()}, headers=user.token)
    assert response.status_code == 201
    return response.json()


def conversion_data(food: dict, unit: dict, **kwargs) -> dict:
    return {"foodId": food["id"], "unitId": unit["id"], "standardQuantity": 5, "standardUnit": "gram", **kwargs}


@pytest.fixture
def food(api_client: TestClient, unique_user: TestUser) -> dict:
    return create_food(api_client, unique_user)


@pytest.fixture
def unit(api_client: TestClient, unique_user: TestUser) -> dict:
    return create_unit(api_client, unique_user)


@pytest.fixture
def conversion(api_client: TestClient, unique_user: TestUser, food: dict, unit: dict) -> dict:
    response = api_client.post(
        api_routes.food_unit_conversions, json=conversion_data(food, unit), headers=unique_user.token
    )
    assert response.status_code == 201
    return response.json()


def test_create_and_read_conversion(
    api_client: TestClient, unique_user: TestUser, conversion: dict, food: dict, unit: dict
):
    assert conversion["foodId"] == food["id"]
    assert conversion["unitId"] == unit["id"]
    assert conversion["standardQuantity"] == 5
    assert conversion["standardUnit"] == "gram"

    response = api_client.get(api_routes.food_unit_conversions_item_id(conversion["id"]), headers=unique_user.token)
    assert response.status_code == 200
    assert response.json() == conversion


def test_list_conversions(api_client: TestClient, unique_user: TestUser, conversion: dict):
    response = api_client.get(api_routes.food_unit_conversions, headers=unique_user.token)
    assert response.status_code == 200
    assert conversion["id"] in [item["id"] for item in response.json()["items"]]


def test_update_conversion(api_client: TestClient, unique_user: TestUser, conversion: dict, food: dict, unit: dict):
    data = conversion_data(food, unit, standardQuantity=7.5, standardUnit="ounce")
    response = api_client.put(
        api_routes.food_unit_conversions_item_id(conversion["id"]), json=data, headers=unique_user.token
    )
    assert response.status_code == 200
    assert response.json()["standardQuantity"] == 7.5
    assert response.json()["standardUnit"] == "ounce"


def test_delete_conversion(api_client: TestClient, unique_user: TestUser, conversion: dict):
    url = api_routes.food_unit_conversions_item_id(conversion["id"])
    assert api_client.delete(url, headers=unique_user.token).status_code == 200
    assert api_client.get(url, headers=unique_user.token).status_code == 404


def test_duplicate_conversion_is_rejected(
    api_client: TestClient, unique_user: TestUser, conversion: dict, food: dict, unit: dict
):
    response = api_client.post(
        api_routes.food_unit_conversions, json=conversion_data(food, unit), headers=unique_user.token
    )
    assert response.status_code == 409


@pytest.mark.parametrize(
    "overrides",
    [{"standardQuantity": 0}, {"standardQuantity": -1}, {"standardUnit": "not-a-unit"}],
)
def test_invalid_conversion_is_rejected(
    api_client: TestClient, unique_user: TestUser, food: dict, unit: dict, overrides: dict
):
    response = api_client.post(
        api_routes.food_unit_conversions, json=conversion_data(food, unit, **overrides), headers=unique_user.token
    )
    assert response.status_code == 422


def test_food_or_unit_of_another_group_is_rejected(
    api_client: TestClient, unique_user: TestUser, unique_user_fn_scoped: TestUser, food: dict, unit: dict
):
    other_food = create_food(api_client, unique_user_fn_scoped)
    other_unit = create_unit(api_client, unique_user_fn_scoped)

    for data in (conversion_data(other_food, unit), conversion_data(food, other_unit)):
        response = api_client.post(api_routes.food_unit_conversions, json=data, headers=unique_user.token)
        assert response.status_code == 404


def test_conversion_is_hidden_from_another_group(
    api_client: TestClient, unique_user_fn_scoped: TestUser, conversion: dict
):
    response = api_client.get(
        api_routes.food_unit_conversions_item_id(conversion["id"]), headers=unique_user_fn_scoped.token
    )
    assert response.status_code == 404


def test_deleting_food_removes_conversion(api_client: TestClient, unique_user: TestUser, conversion: dict, food: dict):
    assert api_client.delete(api_routes.foods_item_id(food["id"]), headers=unique_user.token).status_code == 200
    url = api_routes.food_unit_conversions_item_id(conversion["id"])
    assert api_client.get(url, headers=unique_user.token).status_code == 404


def test_deleting_unit_removes_conversion(api_client: TestClient, unique_user: TestUser, conversion: dict, unit: dict):
    assert api_client.delete(api_routes.units_item_id(unit["id"]), headers=unique_user.token).status_code == 200
    url = api_routes.food_unit_conversions_item_id(conversion["id"])
    assert api_client.get(url, headers=unique_user.token).status_code == 404


def test_update_onto_existing_pair_is_rejected(
    api_client: TestClient, unique_user: TestUser, conversion: dict, food: dict
):
    other_unit = create_unit(api_client, unique_user)
    response = api_client.post(
        api_routes.food_unit_conversions, json=conversion_data(food, other_unit), headers=unique_user.token
    )
    assert response.status_code == 201

    # move the second conversion onto the unit the first one already uses
    response = api_client.put(
        api_routes.food_unit_conversions_item_id(response.json()["id"]),
        json=conversion_data(food, {"id": conversion["unitId"]}),
        headers=unique_user.token,
    )
    assert response.status_code == 409


def test_conversion_cannot_be_changed_from_another_group(
    api_client: TestClient, unique_user_fn_scoped: TestUser, conversion: dict, food: dict, unit: dict
):
    url = api_routes.food_unit_conversions_item_id(conversion["id"])
    other_food = create_food(api_client, unique_user_fn_scoped)
    other_unit = create_unit(api_client, unique_user_fn_scoped)

    response = api_client.put(url, json=conversion_data(other_food, other_unit), headers=unique_user_fn_scoped.token)
    assert response.status_code == 404
    assert api_client.delete(url, headers=unique_user_fn_scoped.token).status_code == 404


def test_update_to_food_of_another_group_is_rejected(
    api_client: TestClient, unique_user: TestUser, unique_user_fn_scoped: TestUser, conversion: dict, unit: dict
):
    other_food = create_food(api_client, unique_user_fn_scoped)
    response = api_client.put(
        api_routes.food_unit_conversions_item_id(conversion["id"]),
        json=conversion_data(other_food, unit),
        headers=unique_user.token,
    )
    assert response.status_code == 404


def test_merging_food_removes_its_conversion(
    api_client: TestClient, unique_user: TestUser, conversion: dict, food: dict
):
    target = create_food(api_client, unique_user)
    response = api_client.put(
        api_routes.foods_merge, json={"fromFood": food["id"], "toFood": target["id"]}, headers=unique_user.token
    )
    assert response.status_code == 200

    url = api_routes.food_unit_conversions_item_id(conversion["id"])
    assert api_client.get(url, headers=unique_user.token).status_code == 404
