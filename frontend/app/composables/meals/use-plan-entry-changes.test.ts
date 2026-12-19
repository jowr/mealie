import { describe, expect, test } from "vitest";
import { dayChangesOf, mealChangesByItem, withDayChanges, withoutDayChanges } from "./use-plan-entry-changes";
import type { MealChange, MealOut } from "~/lib/api/types/household";

const remove: MealChange = { id: "c1", op: "remove", referenceId: "ref-1" };
const setQuantity: MealChange = { id: "c2", op: "set_quantity", referenceId: "ref-2", quantity: 3 };

const asMap = (changes: Record<string, MealChange[]> | null) =>
  ({ mealChanges: changes as unknown as { [k: string]: { [k: string]: unknown }[] } | null });

describe("dayChangesOf", () => {
  test("gives the changes of an item, none for an item without or an entry without a map", () => {
    expect(dayChangesOf(asMap({ a: [remove] }), "a")).toEqual([remove]);
    expect(dayChangesOf(asMap({ a: [remove] }), "b")).toEqual([]);
    expect(dayChangesOf(asMap(null), "a")).toEqual([]);
  });
});

describe("withDayChanges", () => {
  test("replaces the changes of one item and keeps the others", () => {
    expect(withDayChanges(asMap({ a: [remove], b: [setQuantity] }), "a", [setQuantity])).toEqual({ a: [setQuantity], b: [setQuantity] });
  });

  test("removes the key when the list becomes empty", () => {
    expect(withDayChanges(asMap({ a: [remove], b: [setQuantity] }), "a", [])).toEqual({ b: [setQuantity] });
  });

  test("gives null when no key is left", () => {
    expect(withDayChanges(asMap({ a: [remove] }), "a", [])).toBeNull();
    expect(withDayChanges(asMap(null), "a", [])).toBeNull();
  });

  test("does not change the entry it was given", () => {
    const entry = asMap({ a: [remove] });
    withDayChanges(entry, "a", []);
    expect(entry.mealChanges).toEqual({ a: [remove] });
  });
});

describe("withoutDayChanges", () => {
  test("drops the given keys only", () => {
    expect(withoutDayChanges(asMap({ a: [remove], b: [setQuantity], c: [remove] }), ["a", "c", "x"])).toEqual({ b: [setQuantity] });
  });

  test("gives null when nothing is left", () => {
    expect(withoutDayChanges(asMap({ a: [remove] }), ["a"])).toBeNull();
  });
});

describe("mealChangesByItem", () => {
  test("collects the changes of the items of every meal", () => {
    const meals = [
      { items: [{ id: "i1", changes: [remove] }, { id: "i2", changes: [] }] },
      { items: [{ id: "i3", changes: [setQuantity] }] },
    ] as unknown as MealOut[];
    expect(mealChangesByItem(meals).get("i1")).toEqual([remove]);
    expect(mealChangesByItem(meals).get("i3")).toEqual([setQuantity]);
    expect(mealChangesByItem(meals).get("i2")).toEqual([]);
  });
});
