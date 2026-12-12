import type { MealChange, RecipeIngredient } from "~/lib/api/types/household";
import { uuid4 } from "~/composables/use-utils";

/*
 * Turns the ingredients of a recipe plus a list of changes into rows an editor can show,
 * and the edited rows back into a minimal list of changes.
 *
 * Two layers of changes meet here: `baseChanges` are already applied and cannot be edited
 * (the meal's own, when a planned day is edited), `changes` are the layer being edited.
 * The rules follow the server (mealie/services/household_services/meal_service.py).
 */

export interface IngredientFields {
  foodId: string | null;
  unitId: string | null;
  quantity: number | null;
  note: string;
}

export interface ChangeRow extends IngredientFields {
  /** The reference id of the ingredient; for a row added in this layer, the id of its add change */
  key: string;
  /** Text of a line without a food ("salt to taste"), shown when there is no food to name */
  label: string;
  added: boolean;
  removed: boolean;
  /** What this layer starts from; null for a row this layer adds */
  base: IngredientFields | null;
}

export interface BuiltRows {
  rows: ChangeRow[];
  /** Changes of the edited layer that match no row, or that the server reported as stale */
  stale: MealChange[];
}

type IngredientLine = Pick<RecipeIngredient, "referenceId" | "quantity" | "unit" | "food" | "note" | "display">;

function fieldsOf(row: IngredientFields): IngredientFields {
  return { foodId: row.foodId, unitId: row.unitId, quantity: row.quantity, note: row.note };
}

function rowOfIngredient(ingredient: IngredientLine): ChangeRow {
  return {
    key: ingredient.referenceId ?? "",
    label: ingredient.display ?? "",
    added: false,
    removed: false,
    base: null,
    foodId: ingredient.food?.id ?? null,
    unitId: ingredient.unit?.id ?? null,
    quantity: ingredient.quantity ?? null,
    note: ingredient.note ?? "",
  };
}

/** Apply one change to the rows in place; false when it matches nothing. */
function applyChange(rows: ChangeRow[], change: MealChange): boolean {
  if (change.op === "add") {
    if (!change.id || !change.foodId || rows.some(row => row.key === change.id)) {
      return false;
    }
    rows.push({
      key: change.id,
      label: "",
      added: true,
      removed: false,
      base: null,
      foodId: change.foodId,
      unitId: change.unitId ?? null,
      quantity: change.quantity ?? 1,
      note: change.note ?? "",
    });
    return true;
  }

  const row = rows.find(candidate => candidate.key === change.referenceId);
  if (!row) {
    return false;
  }
  if (change.op === "remove") {
    row.removed = true;
    return true;
  }

  // a missing unit keeps the current one, as on the server; a unit cannot be cleared by a change
  row.unitId = change.unitId ?? row.unitId;
  if (change.op === "set_quantity") {
    row.quantity = change.quantity ?? row.quantity;
  }
  else {
    row.foodId = change.foodId ?? row.foodId;
    row.quantity = change.quantity ?? row.quantity;
    row.note = change.note ?? row.note;
  }
  return true;
}

/**
 * Build the rows of a recipe's ingredients.
 *
 * Rows the base changes removed are left out; rows they added or changed look like recipe rows.
 * `staleIds` are ids of changes the server could not apply (for example a deleted food).
 */
export function buildRows(
  ingredients: IngredientLine[],
  baseChanges: MealChange[],
  changes: MealChange[],
  staleIds: string[] = [],
): BuiltRows {
  let rows = ingredients.filter(ingredient => ingredient.referenceId).map(rowOfIngredient);

  for (const change of baseChanges) {
    applyChange(rows, change);
  }
  rows = rows.filter(row => !row.removed);
  for (const row of rows) {
    row.added = false;
    row.base = fieldsOf(row);
  }

  const stale: MealChange[] = [];
  for (const change of changes) {
    const reported = !!change.id && staleIds.includes(change.id);
    if (reported || !applyChange(rows, change)) {
      stale.push(change);
    }
  }
  return { rows, stale };
}

/** An empty row for an ingredient to add; it produces no change until it has a food. */
export function newAddedRow(): ChangeRow {
  return {
    key: uuid4(),
    label: "",
    added: true,
    removed: false,
    base: null,
    foodId: null,
    unitId: null,
    quantity: 1,
    note: "",
  };
}

/** What a row changes against its base; a cleared (null) food, quantity or unit counts as unchanged. */
function differences(row: ChangeRow, base: IngredientFields) {
  return {
    food: !!row.foodId && row.foodId !== base.foodId,
    quantity: row.quantity !== null && row.quantity !== base.quantity,
    unit: row.unitId !== null && row.unitId !== base.unitId,
  };
}

/**
 * Whether a row has an empty quantity where the server needs one.
 *
 * An added row needs a quantity once it has a food, and a row of the recipe needs one when it had
 * one or when its unit was changed. A cleared quantity cannot be sent, so the editor must not
 * save such a row; it would drop the change without a word.
 */
export function isInvalid(row: ChangeRow): boolean {
  if (row.removed || row.quantity !== null) {
    return false;
  }
  if (row.added) {
    return !!row.foodId;
  }
  return !!row.base && (row.base.quantity !== null || differences(row, row.base).unit);
}

/**
 * The smallest list of changes that turns the base rows into the edited rows.
 *
 * An untouched row gives nothing, a touched row one change, a removed added row nothing.
 * A set field that is empty counts as untouched, because the server cannot clear a quantity or unit.
 * A row with an empty quantity it needs (see isInvalid) gives nothing either: callers check
 * isInvalid first and do not save.
 */
export function toChanges(rows: ChangeRow[]): MealChange[] {
  const changes: MealChange[] = [];

  for (const row of rows) {
    if (row.added) {
      if (!row.removed && row.foodId && row.quantity !== null) {
        changes.push({
          id: row.key,
          op: "add",
          foodId: row.foodId,
          unitId: row.unitId,
          quantity: row.quantity,
          note: row.note || null,
        });
      }
      continue;
    }

    const base = row.base;
    if (!base) {
      continue;
    }
    if (row.removed) {
      changes.push({ id: uuid4(), op: "remove", referenceId: row.key });
      continue;
    }

    const changed = differences(row, base);
    if (changed.food) {
      changes.push({
        id: uuid4(),
        op: "replace",
        referenceId: row.key,
        foodId: row.foodId,
        quantity: changed.quantity ? row.quantity : null,
        unitId: changed.unit ? row.unitId : null,
        note: row.note !== base.note ? row.note : null,
      });
    }
    else if (row.quantity !== null && (changed.quantity || changed.unit)) {
      changes.push({
        id: uuid4(),
        op: "set_quantity",
        referenceId: row.key,
        quantity: row.quantity,
        unitId: changed.unit ? row.unitId : null,
      });
    }
  }
  return changes;
}

/** Whether a row differs from what the recipe (with the base changes) gives. */
export function isTouched(row: ChangeRow): boolean {
  if (row.added || row.removed) {
    return true;
  }
  if (!row.base) {
    return false;
  }
  const changed = differences(row, row.base);
  return changed.food || changed.quantity || changed.unit;
}
