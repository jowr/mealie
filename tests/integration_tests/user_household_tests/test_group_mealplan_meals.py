from datetime import datetime
from uuid import UUID

from dateutil.tz import tzlocal
from fastapi.testclient import TestClient

from mealie.schema.recipe.recipe import RecipeDraft
from tests.utils import api_routes, assert_deserialize
from tests.utils.factories import random_string
from tests.utils.fixture_schemas import TestUser

TODAY = datetime.now(tzlocal()).date().isoformat()


def new_recipe(user: TestUser):
    return user.repos.recipes.create(
        RecipeDraft(user_id=user.user_id, group_id=UUID(user.group_id), name=random_string())
    )


def post_meal(api_client: TestClient, user: TestUser, items: list[dict] | None = None) -> dict:
    payload = {"name": random_string(), "servings": 4, "items": items or []}
    response = api_client.post(api_routes.households_meals, json=payload, headers=user.token)
    return assert_deserialize(response, 201)


def entry_payload(**fields) -> dict:
    return {"date": TODAY, "entryType": "dinner", **fields}


def test_plan_entry_with_meal(api_client: TestClient, unique_user: TestUser):
    meal = post_meal(api_client, unique_user)
    other_meal = post_meal(api_client, unique_user)

    response = api_client.post(
        api_routes.households_mealplans,
        json=entry_payload(mealId=meal["id"], mealServings=6),
        headers=unique_user.token,
    )
    entry = assert_deserialize(response, 201)
    assert entry["mealId"] == meal["id"]
    assert entry["mealServings"] == 6
    assert entry["meal"]["id"] == meal["id"]
    assert entry["meal"]["name"] == meal["name"]
    assert entry["recipe"] is None

    fetched = assert_deserialize(
        api_client.get(api_routes.households_mealplans_item_id(entry["id"]), headers=unique_user.token), 200
    )
    assert fetched["meal"]["id"] == meal["id"]

    update = {**entry, "mealId": other_meal["id"], "mealServings": 2}
    response = api_client.put(
        api_routes.households_mealplans_item_id(entry["id"]), json=update, headers=unique_user.token
    )
    updated = assert_deserialize(response, 200)
    assert updated["meal"]["id"] == other_meal["id"]
    assert updated["mealServings"] == 2

    listing = assert_deserialize(api_client.get(api_routes.households_mealplans, headers=unique_user.token), 200)
    assert [e["meal"]["id"] for e in listing["items"] if e["id"] == entry["id"]] == [other_meal["id"]]


def test_plan_entry_needs_exactly_one_of_recipe_meal_and_title(api_client: TestClient, unique_user: TestUser):
    meal = post_meal(api_client, unique_user)
    recipe = new_recipe(unique_user)

    both = entry_payload(mealId=meal["id"], recipeId=str(recipe.id))
    assert api_client.post(api_routes.households_mealplans, json=both, headers=unique_user.token).status_code == 422

    neither = entry_payload()
    assert api_client.post(api_routes.households_mealplans, json=neither, headers=unique_user.token).status_code == 422

    zero_servings = entry_payload(mealId=meal["id"], mealServings=0)
    response = api_client.post(api_routes.households_mealplans, json=zero_servings, headers=unique_user.token)
    assert response.status_code == 422

    # a title alone is still fine
    response = api_client.post(
        api_routes.households_mealplans, json=entry_payload(title=random_string()), headers=unique_user.token
    )
    assert response.status_code == 201


def test_plan_entry_with_meal_of_another_household_is_not_found(
    api_client: TestClient, unique_user: TestUser, h2_user: TestUser
):
    other_meal = post_meal(api_client, h2_user)

    # the same answer as for a recipe that does not exist
    unknown_recipe = entry_payload(recipeId=str(UUID(int=1)))
    assert (
        api_client.post(api_routes.households_mealplans, json=unknown_recipe, headers=unique_user.token).status_code
        == 404
    )

    response = api_client.post(
        api_routes.households_mealplans, json=entry_payload(mealId=other_meal["id"]), headers=unique_user.token
    )
    assert response.status_code == 404

    own = api_client.post(
        api_routes.households_mealplans, json=entry_payload(title=random_string()), headers=unique_user.token
    )
    entry = assert_deserialize(own, 201)
    response = api_client.put(
        api_routes.households_mealplans_item_id(entry["id"]),
        json={**entry, "title": "", "mealId": other_meal["id"]},
        headers=unique_user.token,
    )
    assert response.status_code == 404


def test_deleting_a_meal_deletes_its_plan_entries(api_client: TestClient, unique_user: TestUser):
    # same as a deleted recipe: the entries that use it are deleted, entries without it stay
    meal = post_meal(api_client, unique_user)
    with_meal = assert_deserialize(
        api_client.post(
            api_routes.households_mealplans, json=entry_payload(mealId=meal["id"]), headers=unique_user.token
        ),
        201,
    )
    with_title = assert_deserialize(
        api_client.post(
            api_routes.households_mealplans, json=entry_payload(title=random_string()), headers=unique_user.token
        ),
        201,
    )

    response = api_client.delete(api_routes.households_meals_item_id(meal["id"]), headers=unique_user.token)
    assert response.status_code == 200

    response = api_client.get(api_routes.households_mealplans_item_id(with_meal["id"]), headers=unique_user.token)
    assert response.status_code == 404
    response = api_client.get(api_routes.households_mealplans_item_id(with_title["id"]), headers=unique_user.token)
    assert response.status_code == 200


def test_switching_an_entry_from_a_meal_to_a_recipe_clears_the_servings(api_client: TestClient, unique_user: TestUser):
    meal = post_meal(api_client, unique_user)
    recipe = new_recipe(unique_user)
    entry = assert_deserialize(
        api_client.post(
            api_routes.households_mealplans,
            json=entry_payload(mealId=meal["id"], mealServings=6),
            headers=unique_user.token,
        ),
        201,
    )

    update = {**entry, "mealId": None, "mealServings": 6, "recipeId": str(recipe.id)}
    updated = assert_deserialize(
        api_client.put(api_routes.households_mealplans_item_id(entry["id"]), json=update, headers=unique_user.token),
        200,
    )
    assert updated["mealId"] is None
    assert updated["mealServings"] is None
