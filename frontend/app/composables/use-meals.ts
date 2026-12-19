import type { MealOut } from "~/lib/api/types/household";
import { useUserApi } from "~/composables/api";
import { alert } from "~/composables/use-toast";
import { normalize } from "~/composables/use-utils";

/** The household's meals with a search over meal and recipe names, and delete. */
export function useMeals() {
  const api = useUserApi();
  const i18n = useI18n();

  const meals = ref<MealOut[]>([]);
  const loading = ref(false);
  // set when the last load failed, so the page does not claim there are no meals
  const failed = ref(false);
  const search = ref("");

  async function refresh() {
    loading.value = true;
    const { data } = await api.meals.getAll(1, -1, { orderBy: "name", orderDirection: "asc" });
    failed.value = !data;
    if (data) {
      meals.value = data.items;
    }
    else {
      alert.error(i18n.t("meal.meals-load-failed"));
    }
    loading.value = false;
  }

  // the list is small and already loaded, so search here instead of asking the server again
  const filtered = computed(() => {
    const query = normalize(search.value.trim());
    if (!query) {
      return meals.value;
    }
    return meals.value.filter(meal =>
      [meal.name, ...recipeNames(meal)].some(text => normalize(text).includes(query)),
    );
  });

  async function deleteMeal(meal: MealOut) {
    const { data } = await api.meals.deleteOne(meal.id);
    if (data) {
      await refresh();
    }
    return !!data;
  }

  return { meals, filtered, search, loading, failed, refresh, deleteMeal };
}

/** The names of the recipes in a meal, in item order. */
export function recipeNames(meal: MealOut): string[] {
  return meal.items.flatMap(item => (item.recipe ? [item.recipe.name] : []));
}
