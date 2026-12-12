import { describe, expect, test } from "vitest";
import { buildRows, isInvalid, isTouched, newAddedRow, toChanges } from "./use-meal-changes";
import type { MealChange } from "~/lib/api/types/household";

const GARLIC = "food-garlic";
const ONION = "food-onion";
const GRAM = "unit-g";
const CLOVE = "unit-clove";

function ingredient(referenceId: string, food: string | null, quantity: number | null, unit: string | null, note = "") {
  return {
    referenceId,
    quantity,
    unit: unit ? { id: unit } : null,
    food: food ? { id: food } : null,
    note,
    display: `${quantity ?? ""} ${food ?? "text"}`.trim(),
  } as Parameters<typeof buildRows>[0][number];
}

const ingredients = [
  ingredient("r1", GARLIC, 2, CLOVE),
  ingredient("r2", ONION, 1, null),
  ingredient("r3", null, null, null, "salt to taste"),
];

describe("buildRows", () => {
  test("untouched ingredients make untouched rows and no changes", () => {
    const { rows, stale } = buildRows(ingredients, [], []);
    expect(rows.map(row => row.key)).toEqual(["r1", "r2", "r3"]);
    expect(rows.some(isTouched)).toBe(false);
    expect(toChanges(rows)).toEqual([]);
    expect(stale).toEqual([]);
  });

  test("applies each operation of the edited layer", () => {
    const changes: MealChange[] = [
      { id: "c1", op: "set_quantity", referenceId: "r1", quantity: 4 },
      { id: "c2", op: "replace", referenceId: "r2", foodId: GARLIC },
      { id: "c3", op: "remove", referenceId: "r3" },
      { id: "c4", op: "add", foodId: ONION, quantity: 3, unitId: GRAM },
    ];
    const { rows } = buildRows(ingredients, [], changes);
    expect(rows[0]!.quantity).toBe(4);
    expect(rows[1]!.foodId).toBe(GARLIC);
    expect(rows[1]!.quantity).toBe(1);
    expect(rows[2]!.removed).toBe(true);
    expect(rows[3]).toMatchObject({ key: "c4", added: true, foodId: ONION, unitId: GRAM, quantity: 3 });
  });

  test("an add change needs its id to become a row", () => {
    const withId = buildRows(ingredients, [], [{ id: "a1", op: "add", foodId: ONION, quantity: 2 }]);
    expect(withId.rows[3]).toMatchObject({ key: "a1", added: true, foodId: ONION, quantity: 2 });
    const without = buildRows(ingredients, [], [{ op: "add", foodId: ONION }]);
    expect(without.rows).toHaveLength(3);
    expect(without.stale).toHaveLength(1);
  });

  test("base changes are applied and cannot be edited", () => {
    const base: MealChange[] = [
      { id: "b1", op: "remove", referenceId: "r1" },
      { id: "b2", op: "set_quantity", referenceId: "r2", quantity: 5 },
      { id: "b3", op: "add", foodId: GARLIC, quantity: 1 },
    ];
    const { rows } = buildRows(ingredients, base, []);
    expect(rows.map(row => row.key)).toEqual(["r2", "r3", "b3"]);
    expect(rows[0]!.quantity).toBe(5);
    expect(rows.every(row => !row.added)).toBe(true);
    // the layer above starts from the base state, so nothing is a change yet
    expect(toChanges(rows)).toEqual([]);
  });

  test("a change on a row the base removed is stale", () => {
    const { rows, stale } = buildRows(
      ingredients,
      [{ id: "b1", op: "remove", referenceId: "r1" }],
      [{ id: "c1", op: "set_quantity", referenceId: "r1", quantity: 9 }],
    );
    expect(rows.map(row => row.key)).toEqual(["r2", "r3"]);
    expect(stale.map(change => change.id)).toEqual(["c1"]);
  });

  test("changes the server reported as stale are kept apart", () => {
    const changes: MealChange[] = [{ id: "c1", op: "set_quantity", referenceId: "r1", quantity: 4 }];
    const { rows, stale } = buildRows(ingredients, [], changes, ["c1"]);
    expect(rows[0]!.quantity).toBe(2);
    expect(stale).toEqual(changes);
  });
});

describe("toChanges", () => {
  test("one change per touched row", () => {
    const { rows } = buildRows(ingredients, [], []);
    rows[0]!.quantity = 6;
    rows[0]!.unitId = GRAM;
    rows[1]!.foodId = GARLIC;
    rows[2]!.removed = true;
    const changes = toChanges(rows);
    expect(changes).toHaveLength(3);
    expect(changes[0]).toMatchObject({ op: "set_quantity", referenceId: "r1", quantity: 6, unitId: GRAM });
    expect(changes[1]).toMatchObject({ op: "replace", referenceId: "r2", foodId: GARLIC, quantity: null, unitId: null });
    expect(changes[2]).toMatchObject({ op: "remove", referenceId: "r3" });
  });

  test("a quantity set back to the original gives no change", () => {
    const { rows } = buildRows(ingredients, [], []);
    rows[0]!.quantity = 5;
    rows[0]!.quantity = 2;
    expect(toChanges(rows)).toEqual([]);
  });

  test("a swap that also changes the quantity carries it", () => {
    const { rows } = buildRows(ingredients, [], []);
    rows[1]!.foodId = GARLIC;
    rows[1]!.quantity = 3;
    expect(toChanges(rows)[0]).toMatchObject({ op: "replace", quantity: 3 });
  });

  test("an unset quantity or unit is no change", () => {
    const { rows } = buildRows(ingredients, [], []);
    rows[0]!.quantity = null;
    rows[0]!.unitId = null;
    expect(toChanges(rows)).toEqual([]);
  });

  test("an added row gives one add change under its own id", () => {
    const { rows } = buildRows(ingredients, [], []);
    const added = newAddedRow();
    added.foodId = ONION;
    added.quantity = 2;
    added.note = "chopped";
    expect(toChanges([...rows, added])).toEqual([
      { id: added.key, op: "add", foodId: ONION, unitId: null, quantity: 2, note: "chopped" },
    ]);
  });

  test("an added row without a food, or one that was deleted, gives nothing", () => {
    const empty = newAddedRow();
    const deleted = newAddedRow();
    deleted.foodId = ONION;
    deleted.removed = true;
    expect(toChanges([empty, deleted])).toEqual([]);
  });

  test("rebuilding rows from the produced changes gives the same changes", () => {
    const { rows } = buildRows(ingredients, [], []);
    rows[0]!.quantity = 6;
    rows[2]!.removed = true;
    const added = newAddedRow();
    added.foodId = ONION;
    rows.push(added);

    const first = toChanges(rows);
    const again = toChanges(buildRows(ingredients, [], first).rows);
    expect(again.map(({ op, referenceId, quantity, foodId }) => ({ op, referenceId, quantity, foodId })))
      .toEqual(first.map(({ op, referenceId, quantity, foodId }) => ({ op, referenceId, quantity, foodId })));
  });

  test("an empty quantity is invalid where the server needs one, and gives no null change", () => {
    const { rows } = buildRows(ingredients, [], []);

    // a unit change with the quantity cleared would have been dropped silently
    rows[0]!.unitId = GRAM;
    rows[0]!.quantity = null;
    expect(isInvalid(rows[0]!)).toBe(true);
    expect(isTouched(rows[0]!)).toBe(true);
    expect(toChanges([rows[0]!])).toEqual([]);

    // a line that never had a quantity may stay empty
    expect(isInvalid(rows[2]!)).toBe(false);

    const added = newAddedRow();
    expect(isInvalid(added)).toBe(false);
    added.foodId = ONION;
    added.quantity = null;
    expect(isInvalid(added)).toBe(true);
    expect(toChanges([added])).toEqual([]);
    added.quantity = 2;
    expect(isInvalid(added)).toBe(false);
  });
});
