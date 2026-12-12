import { describe, expect, test } from "vitest";
import { isComplete, newItemDraft, toDraft, toPayload } from "./use-meal-items";
import type { MealItemOut, RecipeSummary } from "~/lib/api/types/household";

const recipe = { id: "recipe-1", name: "Soup" } as RecipeSummary;

describe("isComplete", () => {
  test("every type needs its own field", () => {
    expect(isComplete(newItemDraft("recipe"))).toBe(false);
    expect(isComplete(newItemDraft("recipe", { recipe }))).toBe(true);
    expect(isComplete(newItemDraft("food"))).toBe(false);
    expect(isComplete({ ...newItemDraft("food"), foodId: "food-1" })).toBe(true);
    expect(isComplete({ ...newItemDraft("note"), note: "  " })).toBe(false);
    expect(isComplete({ ...newItemDraft("note"), note: "Bread" })).toBe(true);
    expect(isComplete(newItemDraft("meal"))).toBe(false);
  });
});

describe("toPayload", () => {
  test("a new item has no id and only the fields of its type", () => {
    const payload = toPayload(newItemDraft("recipe", { recipe }));
    expect(payload).toEqual({ itemType: "recipe", scale: 1, recipeId: "recipe-1", changes: [] });
  });

  test("a food item sends quantity, unit and a trimmed note", () => {
    const item = { ...newItemDraft("food"), foodId: "food-1", unitId: "unit-1", quantity: 2, note: " ripe " };
    expect(toPayload(item)).toEqual({
      itemType: "food",
      scale: 1,
      foodId: "food-1",
      unitId: "unit-1",
      quantity: 2,
      note: "ripe",
    });
  });

  test("a saved item keeps its id and changes through a round trip", () => {
    const out = {
      id: "item-1",
      itemType: "recipe",
      scale: 2,
      recipeId: "recipe-1",
      childMealId: null,
      foodId: null,
      unitId: null,
      quantity: null,
      note: null,
      changes: [{ id: "c1", op: "remove", referenceId: "r1" }],
      position: 0,
      recipe,
      food: null,
      unit: null,
      childMeal: null,
    } as MealItemOut;
    expect(toPayload(toDraft(out))).toEqual({
      id: "item-1",
      itemType: "recipe",
      scale: 2,
      recipeId: "recipe-1",
      changes: out.changes,
    });
  });

  test("a note on a recipe item survives a save", () => {
    const draft = { ...newItemDraft("recipe", { recipe }), note: "use the old pot" };
    expect(toPayload(draft)).toMatchObject({ recipeId: "recipe-1", note: "use the old pot" });
  });
});
