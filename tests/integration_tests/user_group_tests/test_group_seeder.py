from fastapi.testclient import TestClient

from mealie.schema.recipe.recipe_food_unit_conversion import FoodUnitConversionSave
from mealie.schema.response.pagination import PaginationQuery
from tests.utils import api_routes
from tests.utils.fixture_schemas import TestUser
from tests.utils.seed_data import seeded_food_names, seeded_label_names, seeded_unit_names

LOCALE = "en-US"


def test_seed_invalid_locale(api_client: TestClient, unique_user: TestUser):
    for route in (api_routes.groups_seeders_foods, api_routes.groups_seeders_units):
        resp = api_client.post(route, json={"locale": "invalid"}, headers=unique_user.token)
        assert resp.status_code == 422


def test_seed_foods(api_client: TestClient, unique_user: TestUser):
    database = unique_user.repos

    foods = database.ingredient_foods.page_all(PaginationQuery(page=1, per_page=-1)).items
    assert len(foods) == 0

    resp = api_client.post(api_routes.groups_seeders_foods, json={"locale": LOCALE}, headers=unique_user.token)
    assert resp.status_code == 200

    foods = database.ingredient_foods.page_all(PaginationQuery(page=1, per_page=-1)).items
    assert {food.name for food in foods} == seeded_food_names(LOCALE)


def test_seed_foods_also_seeds_labels(api_client: TestClient, unique_user_fn_scoped: TestUser):
    unique_user = unique_user_fn_scoped
    database = unique_user.repos

    labels = database.group_multi_purpose_labels.page_all(PaginationQuery(page=1, per_page=-1)).items
    assert len(labels) == 0

    resp = api_client.post(api_routes.groups_seeders_foods, json={"locale": LOCALE}, headers=unique_user.token)
    assert resp.status_code == 200

    labels = database.group_multi_purpose_labels.page_all(PaginationQuery(page=1, per_page=-1)).items
    assert {label.name for label in labels} == seeded_label_names(LOCALE)


def test_seed_foods_links_foods_to_labels(api_client: TestClient, unique_user_fn_scoped: TestUser):
    unique_user = unique_user_fn_scoped
    database = unique_user.repos

    resp = api_client.post(api_routes.groups_seeders_foods, json={"locale": LOCALE}, headers=unique_user.token)
    assert resp.status_code == 200

    foods = database.ingredient_foods.page_all(PaginationQuery(page=1, per_page=-1)).items
    assert foods
    # every seeded food belongs to one of the seeded labels
    assert all(food.label is not None for food in foods)
    assert {food.label.name for food in foods if food.label} <= seeded_label_names(LOCALE)


def test_seed_foods_second_locale_is_not_skipped(api_client: TestClient, unique_user_fn_scoped: TestUser):
    """Seeding a second locale must not be skipped just because the English foods already exist.

    Regression test for #7409: de-duplication keyed off the English seed key rather than the
    localized name, so seeding da-DK after en-US silently created nothing.
    """
    unique_user = unique_user_fn_scoped
    database = unique_user.repos
    other_locale = "da-DK"

    resp = api_client.post(api_routes.groups_seeders_foods, json={"locale": LOCALE}, headers=unique_user.token)
    assert resp.status_code == 200

    resp = api_client.post(api_routes.groups_seeders_foods, json={"locale": other_locale}, headers=unique_user.token)
    assert resp.status_code == 200

    foods = database.ingredient_foods.page_all(PaginationQuery(page=1, per_page=-1)).items
    food_names = {food.name for food in foods}

    # every food unique to the second locale should have been created alongside the English ones
    english_names = seeded_food_names(LOCALE)
    danish_names = seeded_food_names(other_locale)
    assert english_names <= food_names
    assert danish_names - english_names
    assert (danish_names - english_names) <= food_names


def test_seed_units(api_client: TestClient, unique_user: TestUser):
    database = unique_user.repos

    units = database.ingredient_units.page_all(PaginationQuery(page=1, per_page=-1)).items
    assert len(units) == 0

    resp = api_client.post(api_routes.groups_seeders_units, json={"locale": LOCALE}, headers=unique_user.token)
    assert resp.status_code == 200

    units = database.ingredient_units.page_all(PaginationQuery(page=1, per_page=-1)).items
    assert {unit.name for unit in units} == seeded_unit_names(LOCALE)

    units_by_name = {unit.name: unit for unit in units}
    for name, plural in {"slice": "slices", "stalk": "stalks", "sheet": "sheets", "drop": "drops"}.items():
        unit = units_by_name[name]
        assert unit.plural_name == plural
        assert unit.abbreviation == ""

    # Check that the "pint" unit was created and includes standardized data
    pint_found = False
    for unit in units:
        if unit.name != "pint":
            continue

        pint_found = True
        assert unit.standard_quantity == 2
        assert unit.standard_unit == "cup"

    assert pint_found


def _seed_foods_and_units(api_client: TestClient, user: TestUser) -> None:
    for route in (api_routes.groups_seeders_foods, api_routes.groups_seeders_units):
        assert api_client.post(route, json={"locale": LOCALE}, headers=user.token).status_code == 200


def _conversion_names(user: TestUser) -> list[tuple[str, str | None, float]]:
    """Each conversion as (food name, unit name or None for a piece, standard quantity)"""
    food_names = {food.id: food.name for food in user.repos.ingredient_foods.get_all()}
    unit_names = {unit.id: unit.name for unit in user.repos.ingredient_units.get_all()}
    return [
        (food_names[c.food_id], unit_names[c.unit_id] if c.unit_id else None, c.standard_quantity)
        for c in user.repos.food_unit_conversions.get_all()
    ]


def test_seed_food_unit_conversions(api_client: TestClient, unique_user_fn_scoped: TestUser):
    _seed_foods_and_units(api_client, unique_user_fn_scoped)

    resp = api_client.post(
        api_routes.groups_seeders_food_unit_conversions, json={"locale": LOCALE}, headers=unique_user_fn_scoped.token
    )
    assert resp.status_code == 200

    conversions = _conversion_names(unique_user_fn_scoped)
    assert ("garlic", "clove", 5) in conversions
    assert ("onion", None, 150) in conversions


def test_seed_food_unit_conversions_twice_creates_no_duplicates(
    api_client: TestClient, unique_user_fn_scoped: TestUser
):
    _seed_foods_and_units(api_client, unique_user_fn_scoped)
    route = api_routes.groups_seeders_food_unit_conversions

    api_client.post(route, json={"locale": LOCALE}, headers=unique_user_fn_scoped.token)
    first = _conversion_names(unique_user_fn_scoped)
    api_client.post(route, json={"locale": LOCALE}, headers=unique_user_fn_scoped.token)

    assert first
    assert len(_conversion_names(unique_user_fn_scoped)) == len(first)


def test_seed_food_unit_conversions_keeps_existing_value(api_client: TestClient, unique_user_fn_scoped: TestUser):
    user = unique_user_fn_scoped
    _seed_foods_and_units(api_client, user)
    garlic = next(food for food in user.repos.ingredient_foods.get_all() if food.name == "garlic")
    clove = next(unit for unit in user.repos.ingredient_units.get_all() if unit.name == "clove")
    user.repos.food_unit_conversions.create(
        FoodUnitConversionSave(
            group_id=user.group_id, food_id=garlic.id, unit_id=clove.id, standard_quantity=7, standard_unit="gram"
        )
    )

    api_client.post(api_routes.groups_seeders_food_unit_conversions, json={"locale": LOCALE}, headers=user.token)

    garlic_clove = [c for c in _conversion_names(user) if c[:2] == ("garlic", "clove")]
    assert garlic_clove == [("garlic", "clove", 7)]
