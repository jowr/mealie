import type { IngredientFields } from "./use-meal-changes";
import type { MealChange, MealItemCreate, MealItemOut, MealItemType, MealSummary, RecipeSummary } from "~/lib/api/types/household";
import { uuid4 } from "~/composables/use-utils";

/**
 * An item of a meal while it is edited.
 *
 * It carries the picked recipe or meal as a whole (the list shows its name) and keeps the
 * food fields flat, so the food editor can bind to the item itself.
 */
export interface MealItemDraft extends IngredientFields {
  /** Identifies the row in the list; new items have no id until the meal is saved */
  key: string;
  id: string | null;
  itemType: MealItemType;
  scale: number;
  recipe: RecipeSummary | null;
  childMeal: MealSummary | null;
  changes: MealChange[];
}

export function newItemDraft(itemType: MealItemType, picked: { recipe?: RecipeSummary; childMeal?: MealSummary } = {}): MealItemDraft {
  return {
    key: uuid4(),
    id: null,
    itemType,
    scale: 1,
    recipe: picked.recipe ?? null,
    childMeal: picked.childMeal ?? null,
    foodId: null,
    unitId: null,
    quantity: 1,
    note: "",
    changes: [],
  };
}

export function toDraft(item: MealItemOut): MealItemDraft {
  return {
    key: item.id,
    id: item.id,
    itemType: item.itemType,
    scale: item.scale,
    recipe: item.recipe,
    childMeal: item.childMeal,
    foodId: item.foodId,
    unitId: item.unitId,
    quantity: item.quantity,
    note: item.note ?? "",
    changes: item.changes as unknown as MealChange[],
  };
}

/** Whether the item has what its type needs; the server rejects the meal otherwise. */
export function isComplete(item: MealItemDraft): boolean {
  switch (item.itemType) {
    case "recipe": return !!item.recipe && item.scale > 0;
    case "meal": return !!item.childMeal && item.scale > 0;
    case "food": return !!item.foodId;
    case "note": return !!item.note.trim();
  }
}

/** The item as the API takes it: only the fields of its type, and the id only when it already exists. */
export function toPayload(item: MealItemDraft): MealItemCreate {
  const payload: MealItemCreate = { itemType: item.itemType, scale: item.scale };
  if (item.id) {
    payload.id = item.id;
  }
  switch (item.itemType) {
    case "recipe":
      payload.recipeId = item.recipe?.id;
      payload.changes = item.changes as unknown as MealItemCreate["changes"];
      // the editor has no field for it, but the server stores it, so a note set through the API survives a save
      if (item.note.trim()) {
        payload.note = item.note.trim();
      }
      break;
    case "meal":
      payload.childMealId = item.childMeal?.id;
      break;
    case "food":
      payload.foodId = item.foodId;
      payload.unitId = item.unitId;
      payload.quantity = item.quantity;
      payload.note = item.note.trim() || null;
      break;
    case "note":
      payload.note = item.note.trim();
      break;
  }
  return payload;
}
