import type { MealChange, MealOut } from "~/lib/api/types/household";
import type { PlanEntryOut } from "~/lib/api/types/meal-plan";

/*
 * Reads and edits the day's changes of a meal plan entry, a map from meal item id to changes.
 * The generated type of the map is a loose record, hence the casts through unknown.
 */

type MealChanges = NonNullable<PlanEntryOut["mealChanges"]>;

/** The changes a planned day makes to one item of the meal. */
export function dayChangesOf(entry: Pick<PlanEntryOut, "mealChanges">, itemId: string): MealChange[] {
  return (entry.mealChanges?.[itemId] ?? []) as unknown as MealChange[];
}

/** Null when no key is left, which is how the API stores an entry without day changes. */
function nullIfEmpty(changes: MealChanges): PlanEntryOut["mealChanges"] {
  return Object.keys(changes).length ? changes : null;
}

/** The map with the changes of one item replaced; the key is removed when the list is empty. */
export function withDayChanges(
  entry: Pick<PlanEntryOut, "mealChanges">,
  itemId: string,
  changes: MealChange[],
): PlanEntryOut["mealChanges"] {
  const others = Object.entries(entry.mealChanges ?? {}).filter(([id]) => id !== itemId);
  const own: [string, MealChanges[string]][] = changes.length ? [[itemId, changes as unknown as MealChanges[string]]] : [];
  return nullIfEmpty(Object.fromEntries([...others, ...own]));
}

/** The map without the given keys, for changes whose meal item is gone. */
export function withoutDayChanges(
  entry: Pick<PlanEntryOut, "mealChanges">,
  itemIds: string[],
): PlanEntryOut["mealChanges"] {
  return nullIfEmpty(Object.fromEntries(Object.entries(entry.mealChanges ?? {}).filter(([id]) => !itemIds.includes(id))));
}

/** The meal's own changes by item id, over the given meals; the day's changes may address items of child meals. */
export function mealChangesByItem(meals: MealOut[]): Map<string, MealChange[]> {
  return new Map(meals.flatMap(meal => meal.items.map(item => [item.id, item.changes as unknown as MealChange[]] as const)));
}
