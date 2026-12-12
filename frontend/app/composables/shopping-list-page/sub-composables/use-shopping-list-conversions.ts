import type {
  IngredientFoodOut,
  IngredientUnitOut,
  ShoppingListMissingConversionOut,
  ShoppingListOut,
} from "~/lib/api/types/household";
import type { StandardizedUnitType } from "~/lib/api/types/non-generated";
import type { FoodUnitConversionOut } from "~/lib/api/types/recipe";
import { useUserApi } from "~/composables/api";
import { useFoodUnitConversionStore } from "~/composables/store/use-food-unit-conversion-store";

export interface ConversionQuestion {
  food: IngredientFoodOut;
  unit: IngredientUnitOut | null;
}

// a null unit means one piece of the food
function questionKey(question: ConversionQuestion) {
  return `${question.food.id}:${question.unit?.id ?? ""}`;
}

/**
 * Composable for asking the user how much a unit of a food is, so items in
 * units that do not convert can be combined on the list. An answer is stored
 * as a food unit conversion, so the same question is never asked again.
 */
export function useShoppingListConversions(
  shoppingList: Ref<ShoppingListOut | null>,
  refresh: () => void | Promise<void>,
) {
  const userApi = useUserApi();
  // answers go through the shared store, so the conversions page and the weight view see them;
  // lazy, so a list that never asks does not load every conversion
  const { actions: conversionActions } = useFoodUnitConversionStore(undefined, { lazy: true });

  const missing = ref<ShoppingListMissingConversionOut[]>([]);
  const skipped = ref(new Set<string>());
  const bannerDismissed = ref(false);

  // everything that could still be asked, in the order the backend lists it
  const pendingQuestions = computed<ConversionQuestion[]>(() =>
    missing.value
      .flatMap(entry => entry.units.map(unit => ({ food: entry.food, unit })))
      .filter(question => !skipped.value.has(questionKey(question))),
  );
  const showBanner = computed(() => !bannerDismissed.value && pendingQuestions.value.length > 0);

  async function fetchMissing() {
    if (!shoppingList.value) {
      return;
    }
    const { data } = await userApi.shopping.lists.getMissingConversions(shoppingList.value.id);
    missing.value = data ?? [];
  }

  // Ask again only when the unchecked items change (food or unit added, removed, checked),
  // not on every poll of the list.
  const itemsKey = computed(() =>
    (shoppingList.value?.listItems ?? [])
      .filter(item => !item.checked)
      .map(item => `${item.id}:${item.foodId}:${item.unitId}`)
      .join(","),
  );
  watch(itemsKey, fetchMissing, { immediate: true });

  // The dialog walks through a copy of the questions, so a refetch in the background
  // cannot change the question under the user's hands.
  const dialog = ref(false);
  const questions = ref<ConversionQuestion[]>([]);
  const step = ref(0);
  const answered = ref(0);
  const quantity = ref<number | null>(null);
  const standardUnit = ref<StandardizedUnitType>("gram");

  const saving = ref(false);

  const current = computed(() => questions.value[step.value] ?? null);
  const canSave = computed(() => !saving.value && !!current.value && !!quantity.value && quantity.value > 0);

  function openDialog() {
    questions.value = [...pendingQuestions.value];
    step.value = 0;
    answered.value = 0;
    quantity.value = null;
    standardUnit.value = "gram";
    dialog.value = questions.value.length > 0;
  }

  async function finishDialog() {
    dialog.value = false;
    if (answered.value === 0 || !shoppingList.value) {
      return;
    }
    answered.value = 0;

    // the request fails with an alert, and the list is refreshed either way
    await userApi.shopping.lists.consolidate(shoppingList.value.id);
    await refresh();
    await fetchMissing();
  }

  async function nextQuestion() {
    step.value += 1;
    quantity.value = null;
    standardUnit.value = "gram";
    if (step.value >= questions.value.length) {
      await finishDialog();
    }
  }

  async function saveAnswer() {
    if (!current.value || !canSave.value) {
      return;
    }

    // a double click must not save the same answer twice
    saving.value = true;
    try {
      // the store takes the saved shape, but the API only reads the fields of a create body
      const data = await conversionActions.createOne({
        foodId: current.value.food.id,
        unitId: current.value.unit?.id ?? null,
        standardQuantity: quantity.value!,
        standardUnit: standardUnit.value,
      } as FoodUnitConversionOut);

      // on an error the alert is already shown and the question stays open
      if (!data) {
        return;
      }
    }
    finally {
      saving.value = false;
    }
    answered.value += 1;

    // One answer can settle more questions (a food with mixed units), so drop the ones the
    // backend no longer reports. Costs one extra request per answer.
    await fetchMissing();
    const reported = new Set(
      missing.value.flatMap(entry => entry.units.map(unit => questionKey({ food: entry.food, unit }))),
    );
    questions.value = questions.value.filter((question, index) => index <= step.value || reported.has(questionKey(question)));
    await nextQuestion();
  }

  async function skipQuestion() {
    if (!current.value) {
      return;
    }
    skipped.value.add(questionKey(current.value));
    await nextQuestion();
  }

  return {
    showBanner,
    dismissBanner: () => {
      bannerDismissed.value = true;
    },
    conversionDialog: dialog,
    conversionQuestion: current,
    conversionStep: step,
    conversionCount: computed(() => questions.value.length),
    conversionQuantity: quantity,
    conversionStandardUnit: standardUnit,
    canSaveConversion: canSave,
    openConversionDialog: openDialog,
    finishConversionDialog: finishDialog,
    saveConversion: saveAnswer,
    skipConversion: skipQuestion,
  };
}
