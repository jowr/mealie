from uuid import uuid4

import pytest
from pydantic import ValidationError

from mealie.schema.household.meal import MealChange, MealChangeOp
from mealie.schema.recipe.recipe import RecipeDraft
from mealie.schema.recipe.recipe_ingredient import (
    IngredientFoodOut,
    IngredientUnitOut,
    RecipeIngredient,
    RecipeIngredientSubstitution,
)
from mealie.services.household_services.meal_service import apply_changes

GROUP_ID = uuid4()


def food(name: str) -> IngredientFoodOut:
    return IngredientFoodOut(id=uuid4(), name=name, group_id=GROUP_ID)


def unit(name: str) -> IngredientUnitOut:
    return IngredientUnitOut(id=uuid4(), name=name, group_id=GROUP_ID, fraction=False)


garlic, onion, cream, coconut = food("garlic"), food("onion"), food("cream"), food("coconut milk")
clove, gram = unit("clove"), unit("gram")
FOODS = {f.id: f for f in (garlic, onion, cream, coconut)}
UNITS = {u.id: u for u in (clove, gram)}


def ingredients() -> list[RecipeIngredient]:
    return [
        RecipeIngredient(food=garlic, unit=clove, quantity=2),
        RecipeIngredient(food=onion, quantity=1),
        RecipeIngredient(food=cream, unit=gram, quantity=200, note="cold"),
    ]


def apply(base: list[RecipeIngredient], *changes: MealChange):
    return apply_changes(base, list(changes), FOODS, UNITS)


def test_remove():
    base = ingredients()
    result = apply(base, MealChange(op=MealChangeOp.remove, reference_id=base[1].reference_id))
    assert [i.food.name for i in result.ingredients if i.food] == ["garlic", "cream"]
    assert result.removed == [base[1]]
    assert result.states == {}


def test_set_quantity_keeps_and_replaces_unit():
    base = ingredients()
    keep = apply(base, MealChange(op=MealChangeOp.set_quantity, reference_id=base[2].reference_id, quantity=300))
    assert (keep.ingredients[2].quantity, keep.ingredients[2].unit) == (300, gram)
    assert keep.states == {base[2].reference_id: "changed"}

    swap = apply(
        base, MealChange(op=MealChangeOp.set_quantity, reference_id=base[2].reference_id, quantity=1, unit_id=clove.id)
    )
    assert swap.ingredients[2].unit == clove


def test_replace_keeps_or_overrides_quantity_unit_and_note():
    base = ingredients()
    ref = base[2].reference_id
    kept = apply(base, MealChange(op=MealChangeOp.replace, reference_id=ref, food_id=coconut.id)).ingredients[2]
    assert (kept.food, kept.quantity, kept.unit, kept.note) == (coconut, 200, gram, "cold")
    assert kept.reference_id == ref

    over = apply(
        base,
        MealChange(
            op=MealChangeOp.replace, reference_id=ref, food_id=coconut.id, quantity=3, unit_id=clove.id, note="warm"
        ),
    ).ingredients[2]
    assert (over.quantity, over.unit, over.note) == (3, clove, "warm")


def test_replace_on_sub_recipe_line_clears_the_reference():
    line = RecipeIngredient(referenced_recipe=RecipeDraft(name="sauce"), quantity=1)
    result = apply([line], MealChange(op=MealChangeOp.replace, reference_id=line.reference_id, food_id=cream.id))
    assert result.ingredients[0].referenced_recipe is None
    assert result.ingredients[0].food == cream


def test_add_then_set_quantity_then_remove_the_added_ingredient():
    base = ingredients()
    add = MealChange(op=MealChangeOp.add, food_id=onion.id)
    result = apply(base, add)
    assert result.ingredients[-1].reference_id == add.id
    assert result.ingredients[-1].quantity == 1
    assert result.states == {add.id: "added"}

    result = apply(base, add, MealChange(op=MealChangeOp.set_quantity, reference_id=add.id, quantity=5))
    assert result.ingredients[-1].quantity == 5
    assert result.states == {add.id: "added"}

    result = apply(
        base,
        add,
        MealChange(op=MealChangeOp.set_quantity, reference_id=add.id, quantity=5),
        MealChange(op=MealChangeOp.remove, reference_id=add.id),
    )
    assert len(result.ingredients) == 3
    assert result.removed == [] and result.states == {} and result.stale == []


def test_stale_reference_and_unknown_food_or_unit():
    base = ingredients()
    ref = base[0].reference_id
    gone = MealChange(op=MealChangeOp.remove, reference_id=uuid4())
    bad_food = MealChange(op=MealChangeOp.replace, reference_id=ref, food_id=uuid4())
    bad_unit = MealChange(op=MealChangeOp.set_quantity, reference_id=ref, quantity=1, unit_id=uuid4())
    bad_add = MealChange(op=MealChangeOp.add, food_id=uuid4())
    result = apply(base, gone, bad_food, bad_unit, bad_add)
    assert result.stale == [gone, bad_food, bad_unit, bad_add]
    assert result.ingredients == base
    assert result.states == {}


def test_input_is_not_modified():
    base = ingredients()
    before = [i.model_copy(deep=True) for i in base]
    apply(
        base,
        MealChange(op=MealChangeOp.set_quantity, reference_id=base[0].reference_id, quantity=9),
        MealChange(op=MealChangeOp.replace, reference_id=base[2].reference_id, food_id=coconut.id),
        MealChange(op=MealChangeOp.remove, reference_id=base[1].reference_id),
    )
    assert base == before


def test_display_follows_the_change():
    base = ingredients()
    result = apply(
        base,
        MealChange(op=MealChangeOp.set_quantity, reference_id=base[0].reference_id, quantity=4),
        MealChange(op=MealChangeOp.replace, reference_id=base[2].reference_id, food_id=coconut.id, quantity=100),
    )
    assert base[0].display == "2 clove garlic"
    assert result.ingredients[0].display == "4 clove garlic"
    assert result.ingredients[2].display == "100 gram coconut milk cold"


def test_two_layers_in_one_list():
    base = ingredients()
    garlic_ref, onion_ref = base[0].reference_id, base[1].reference_id
    meal_layer = [
        MealChange(op=MealChangeOp.set_quantity, reference_id=garlic_ref, quantity=4),
        MealChange(op=MealChangeOp.remove, reference_id=onion_ref),
    ]
    day_layer = [
        MealChange(op=MealChangeOp.set_quantity, reference_id=garlic_ref, quantity=6),
        MealChange(op=MealChangeOp.set_quantity, reference_id=onion_ref, quantity=2),  # onion is already gone
    ]
    result = apply_changes(base, meal_layer + day_layer, FOODS, UNITS)
    assert result.ingredients[0].quantity == 6
    assert result.stale == [day_layer[1]]
    assert result.removed == [base[1]]


@pytest.mark.parametrize(
    "fields",
    [
        {"op": "remove"},
        {"op": "set_quantity", "reference_id": uuid4()},
        {"op": "replace", "reference_id": uuid4()},
        {"op": "add"},
        {"op": "add", "food_id": uuid4(), "quantity": -1},
    ],
)
def test_change_needs_the_fields_of_its_op(fields):
    with pytest.raises(ValidationError):
        MealChange(**fields)


def test_add_with_the_id_of_an_existing_ingredient_is_stale():
    base = ingredients()
    clash = MealChange(id=base[0].reference_id, op=MealChangeOp.add, food_id=onion.id)
    result = apply(base, clash)
    assert result.stale == [clash]
    assert result.ingredients == base
    assert result.states == {}

    # the same holds for a second add with the id of the first
    first = MealChange(op=MealChangeOp.add, food_id=onion.id)
    second = MealChange(id=first.id, op=MealChangeOp.add, food_id=cream.id)
    result = apply(base, first, second)
    assert result.stale == [second]
    assert len(result.ingredients) == 4


def test_changed_ingredient_keeps_every_other_field():
    line = RecipeIngredient(
        title="Sauce",
        original_text="2 cloves garlic",
        substitutions=[RecipeIngredientSubstitution(note="shallot")],
        food=garlic,
        unit=clove,
        quantity=2,
        note="minced",
        referenced_recipe=RecipeDraft(name="sauce"),
    )
    set_quantity = MealChange(op=MealChangeOp.set_quantity, reference_id=line.reference_id, quantity=7)
    replace = MealChange(op=MealChangeOp.replace, reference_id=line.reference_id, food_id=onion.id)

    # a field added to RecipeIngredient later is covered because the loop runs over all of them
    for change, changed_fields in ((set_quantity, {"quantity"}), (replace, {"food", "referenced_recipe"})):
        new = apply([line], change).ingredients[0]
        for name in RecipeIngredient.model_fields.keys() - changed_fields - {"display"}:
            assert getattr(new, name) == getattr(line, name), name
