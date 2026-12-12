import { addMealsToList } from "./use-add-meal-to-shopping-list";
import type { MealToAdd } from "./use-add-meal-to-shopping-list";
import { useUserApi } from "~/composables/api";
import { useAddToShoppingListDialog } from "~/composables/shopping-list-page/use-add-to-shopping-list-dialog";
import { alert } from "~/composables/use-toast";
import type { ScaledRecipe } from "~/composables/use-group-mealplan";
import type { ShoppingListSummary } from "~/lib/api/types/household";

/**
 * "Add all to list" for the recipes and meals of a day or a week.
 *
 * Recipes go through the recipe dialog, which also adds the planned meals once its recipes are
 * added (it is given `meals`). When there are only meals, there is nothing to review, so the list
 * is asked for and the meals are added straight away.
 */
export function useAddPlanToShoppingList(plan: MaybeRefOrGetter<{ recipes: ScaledRecipe[]; meals: MealToAdd[] }>) {
  const api = useUserApi();
  const i18n = useI18n();
  const router = useRouter();

  const recipeDialog = useAddToShoppingListDialog();
  const mealDialog = useAddToShoppingListDialog();

  const recipes = computed(() => toValue(plan).recipes);
  const meals = computed(() => toValue(plan).meals);
  const hasEntries = computed(() => recipes.value.length > 0 || meals.value.length > 0);
  const adding = ref(false);

  const loading = computed(() => recipeDialog.addAllLoading.value || mealDialog.addAllLoading.value);

  async function start() {
    if (recipes.value.length) {
      await recipeDialog.addAllToList();
    }
    else if (meals.value.length) {
      await mealDialog.addAllToList();
    }
  }

  async function addMealsOnly(list: ShoppingListSummary) {
    if (adding.value) {
      return;
    }
    adding.value = true;
    const count = await addMealsToList(api, list.id, meals.value);
    adding.value = false;
    mealDialog.open.value = false;

    if (count) {
      alert.success(i18n.t("meal-plan.meals-added-to-list", count), null, {
        action: {
          message: i18n.t("general.view"),
          onClick: () => router.push(`/shopping-lists/${list.id}`),
        },
      });
    }
  }

  return {
    recipes,
    meals,
    hasEntries,
    loading,
    adding,
    start,
    addMealsOnly,
    recipeDialogOpen: recipeDialog.open,
    recipeLists: recipeDialog.shoppingLists,
    addRecipeList: recipeDialog.addShoppingList,
    mealDialogOpen: mealDialog.open,
    mealLists: mealDialog.shoppingLists,
  };
}
