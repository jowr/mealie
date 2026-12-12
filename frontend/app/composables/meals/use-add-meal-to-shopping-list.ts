import type { ShoppingListSummary } from "~/lib/api/types/household";
import { useUserApi } from "~/composables/api";
import { useAddToShoppingListDialog } from "~/composables/shopping-list-page/use-add-to-shopping-list-dialog";
import { alert } from "~/composables/use-toast";

export interface MealToAdd {
  mealId: string;
  servings: number;
  /** Set for a planned meal, so the day's changes go on the list */
  planEntryId?: number | null;
}

/**
 * Add planned meals to a list, one request per meal so each gets its own day's changes.
 *
 * The requests run one after the other, because two meals sharing a food merge into the same list
 * item. Returns how many were added; failures are reported by the request layer.
 */
export async function addMealsToList(api: ReturnType<typeof useUserApi>, listId: string, meals: MealToAdd[]): Promise<number> {
  let added = 0;
  for (const { mealId, servings, planEntryId } of meals) {
    const { data } = await api.shopping.lists.addMeal(listId, { mealId, servings, planEntryId });
    if (data) {
      added += 1;
    }
  }
  return added;
}

/**
 * Pick a shopping list and add a meal to it. Used by the cooking view and the meal planner.
 *
 * Failures are reported by the request layer, so only the success notice is shown here.
 */
export function useAddMealToShoppingList() {
  const api = useUserApi();
  const i18n = useI18n();
  const router = useRouter();
  const { shoppingLists, open, getShoppingLists } = useAddToShoppingListDialog();

  const target = ref<MealToAdd | null>(null);
  const adding = ref(false);

  /** Load the lists and open the picker for this meal. */
  async function pickList(meal: MealToAdd) {
    target.value = meal;
    await getShoppingLists();
    open.value = true;
  }

  async function addToList(list: ShoppingListSummary) {
    if (!target.value || adding.value) {
      return;
    }
    adding.value = true;
    const { mealId, servings, planEntryId } = target.value;
    const { data } = await api.shopping.lists.addMeal(list.id, { mealId, servings, planEntryId });
    adding.value = false;
    open.value = false;

    if (data) {
      alert.success(i18n.t("meal.added-to-list"), null, {
        action: {
          message: i18n.t("general.view"),
          onClick: () => router.push(`/shopping-lists/${list.id}`),
        },
      });
    }
    return !!data;
  }

  return { shoppingLists, pickerOpen: open, target, adding, pickList, addToList };
}
