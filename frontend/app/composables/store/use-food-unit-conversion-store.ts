import type { Composer } from "vue-i18n";
import { useStoreActions } from "../partials/use-actions-factory";
import type { FoodUnitConversionOut } from "~/lib/api/types/recipe";
import { useUserApi } from "~/composables/api";

const store: Ref<FoodUnitConversionOut[]> = ref([]);
const loading = ref(false);
const initialized = ref(false);

export function resetFoodUnitConversionStore() {
  store.value = [];
  loading.value = false;
  initialized.value = false;
}

export const useFoodUnitConversionStore = function (i18n?: Composer, options: { lazy?: boolean } = {}) {
  const api = useUserApi(i18n);

  // A conversion has no name column, so the factory's default order by name is a 400.
  // useStore only applies extra params to its own refresh, not to the refreshes inside
  // updateOne and deleteOne, so the actions are built directly with default params.
  const actions = useStoreActions<FoodUnitConversionOut>(
    "food-unit-conversion-store",
    api.foodUnitConversions,
    store,
    loading,
    initialized,
    { orderBy: "standard_quantity" },
  );

  // Loads once for the whole app; a page that needs the conversions only sometimes calls this
  // when it does, instead of paying for the request on every visit.
  function ensureLoaded() {
    if (!loading.value && !initialized.value) {
      actions.refresh();
    }
  }
  if (!options.lazy) {
    ensureLoaded();
  }

  return { store, actions, ensureLoaded };
};
