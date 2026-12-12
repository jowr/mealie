import { describe, expect, test } from "vitest";
import { makeWrapper } from "~/tests/utils";
import type { FoodUnitConversionOut, IngredientUnitCreate, RecipeIngredient } from "~/lib/api/types/recipe";
import { ingredientWeight, useUnitConversion } from "../use-unit-conversion";

const { convertIngredientToWeight } = makeWrapper(() => useUnitConversion());

const garlic = { id: "garlic", name: "garlic" };
const flour = { id: "flour", name: "flour" };

const ingredient = (
  quantity: number,
  unit: Partial<IngredientUnitCreate> | null,
  food: { id: string; name: string } | null = garlic,
): RecipeIngredient => ({
  quantity,
  food,
  unit: unit === null ? null : { id: "unit", name: "unit", ...unit },
});

const clove = { id: "clove", name: "clove" };
const cup = { id: "cup", name: "cup", standardUnit: "cup", standardQuantity: 1 };

const conversion = (
  foodId: string,
  unitId: string | null,
  standardQuantity: number,
  standardUnit: FoodUnitConversionOut["standardUnit"] = "gram",
): FoodUnitConversionOut => ({ id: `${foodId}-${unitId}`, groupId: "group", foodId, unitId, standardQuantity, standardUnit });

const conversions = [
  conversion("garlic", "clove", 5),
  conversion("garlic", null, 40),
  conversion("flour", "cup", 120),
];

describe("ingredientWeight", () => {
  test("uses the food's conversion for its unit", () => {
    const weight = ingredientWeight(ingredient(3, clove), conversions);
    expect(weight?.quantity).toBe(15);
    expect(weight?.rung.unit).toBe("gram");
  });

  test("uses the piece conversion of a food without a unit", () => {
    expect(ingredientWeight(ingredient(2, null), conversions)?.quantity).toBe(80);
  });

  test("uses the standard weight of a unit, no food conversion needed", () => {
    const ounce = { name: "ounce", standardUnit: "ounce", standardQuantity: 1 };
    // 2 oz is 56.7 g, rounded the way the metric unit system rounds
    expect(ingredientWeight(ingredient(2, ounce, flour), [])?.quantity).toBe(56);
  });

  test("a food conversion for a unit overrides the unit's own mass data", () => {
    const ounce = { id: "ounce", name: "ounce", standardUnit: "ounce", standardQuantity: 1 };
    const withOverride = [...conversions, conversion("flour", "ounce", 30)];
    expect(ingredientWeight(ingredient(2, ounce, flour), withOverride)?.quantity).toBe(60);
  });

  test("leaves a volume without a food conversion alone", () => {
    expect(ingredientWeight(ingredient(1, cup, garlic), conversions)).toBeNull();
  });

  test("converts a volume when its food has a conversion to grams", () => {
    expect(ingredientWeight(ingredient(2, cup, flour), conversions)?.quantity).toBe(240);
  });

  test("ignores a conversion to a volume", () => {
    expect(ingredientWeight(ingredient(1, clove), [conversion("garlic", "clove", 5, "milliliter")])).toBeNull();
  });

  test("leaves an ingredient without unit and conversion alone", () => {
    expect(ingredientWeight(ingredient(2, null, flour), conversions)).toBeNull();
    expect(ingredientWeight(ingredient(2, null, null), conversions)).toBeNull();
  });

  test("leaves an ingredient without a quantity alone", () => {
    expect(ingredientWeight({ ...ingredient(1, clove), quantity: null }, conversions)).toBeNull();
  });

  test("applies the scale before converting and picks the unit from the scaled weight", () => {
    const scaled = ingredientWeight(ingredient(2, clove), conversions, 3);
    expect(scaled?.quantity).toBe(30);

    // 2 cloves at 100x is 1000 g, which reads as 1 kg
    const large = ingredientWeight(ingredient(2, clove), conversions, 100);
    expect(large?.rung.unit).toBe("kilogram");
    expect(large?.quantity).toBe(1);
  });
});

describe("convertIngredientToWeight", () => {
  test("returns an ingredient without a known weight with the same identity", () => {
    const input = ingredient(1, cup, garlic);
    expect(convertIngredientToWeight(input, conversions)).toBe(input);
  });

  test("divides the scale back out and keeps the rest of the ingredient", () => {
    const input = { ...ingredient(2, clove), note: "peeled" };
    const converted = convertIngredientToWeight(input, conversions, 100);

    // 1 kg shown for the whole page, so 0.01 kg per unit of scale
    expect(converted.quantity).toBeCloseTo(0.01, 9);
    expect(converted.unit?.name).toBe("kilogram");
    expect(converted.note).toBe("peeled");
    expect(converted.food).toBe(input.food);
  });
});
