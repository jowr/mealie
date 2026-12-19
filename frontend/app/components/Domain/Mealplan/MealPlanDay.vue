<template>
  <RecipeDialogAddToShoppingList
    v-model="addToList.recipeDialogOpen"
    :recipes="recipes"
    :meals="meals"
    :shopping-lists="addToList.recipeLists"
    @list-created="addToList.addRecipeList"
  />
  <MealDialogAddToShoppingList
    v-model="addToList.mealDialogOpen"
    :lists="addToList.mealLists ?? []"
    :text="$t('meal-plan.add-meals-to-list', meals.length)"
    :loading="addToList.adding"
    @select="addToList.addMealsOnly"
  />
  <GroupMealPlanEntryDialog
    v-model="dialog.open"
    :entry="dialog.entry"
    :date="dialog.date"
    :end-date="endDate"
    @create="actions.createOne($event)"
    @update="actions.updateOne($event)"
  />
  <template v-if="inlineActions">
    <MealPlanDayHeader :day="day" :end-date="endDate" />
    <slot />
    <!-- Day Column Actions -->
    <div class="d-flex justify-end">
      <BaseButtonGroup
        v-bind="bindings"
        :buttons="[...commonButtons, ...inlineButtons]"
      />
    </div>
  </template>
  <template v-else>
    <MealPlanDayHeader :day="day" :end-date="endDate">
      <BaseButtonGroup
        v-bind="bindings"
        :buttons="[{
          icon: $globals.icons.dotsVertical,
          event: '',
          text: '',
          children: [
            {
              text: endDate ? $t('meal-plan.add-week-to-list') : $t('meal-plan.add-day-to-list'),
              icon: $globals.icons.cartCheck,
              event: 'shopping-list',
              loading: addToList.loading,
              disabled: !addToList.hasEntries,
            },
            ...commonButtons,
            ...inlineButtons,
          ],
        }]"
      />
    </MealPlanDayHeader>
    <slot />
  </template>
</template>

<script setup lang="ts">
import { format } from "date-fns";
import { useUserApi } from "~/composables/api";
import MealDialogAddToShoppingList from "~/components/Domain/Meal/MealDialogAddToShoppingList.vue";
import { useAddPlanToShoppingList } from "~/composables/meals/use-add-plan-to-shopping-list";
import type { MealToAdd } from "~/composables/meals/use-add-meal-to-shopping-list";
import type { ScaledRecipe } from "~/composables/use-group-mealplan";
import type { PlanEntryType, PlanEntryOut } from "~/lib/api/types/meal-plan";

interface Props {
  recipes?: ScaledRecipe[];
  /** Planned meals, added to a list through the meal route */
  meals?: MealToAdd[];
  day: Date;
  /** Set for a week, whose meals aren't planned for a specific day */
  endDate?: Date | null;
  actions: ReturnType<typeof useMealplans>["actions"];
  inlineActions?: boolean;
}

const { $globals } = useNuxtApp();
const i18n = useI18n();
const api = useUserApi();
const props = withDefaults(defineProps<Props>(), {
  recipes: () => [],
  meals: () => [],
  endDate: null,
  meal: () => ({}),
});

// reactive() unwraps the refs, so the template reads and sets them without .value
const addToList = reactive(useAddPlanToShoppingList(() => ({ recipes: props.recipes, meals: props.meals })));

const commonButtons = [
  {
    icon: $globals.icons.createAlt,
    text: i18n.t("general.new"),
    event: "create",
  },
  {
    icon: $globals.icons.potSteam,
    text: i18n.t("meal-plan.random-dinner"),
    event: "randomDinner",
  },
  {
    icon: $globals.icons.bowlMixOutline,
    text: i18n.t("meal-plan.random-side"),
    event: "randomSide",
  },
];
const randomButtons = [
  {
    icon: $globals.icons.diceMultiple,
    text: i18n.t("meal-plan.breakfast"),
    event: "randomBreakfast",
  },
  {
    icon: $globals.icons.diceMultiple,
    text: i18n.t("meal-plan.lunch"),
    event: "randomLunch",
  },
  {
    icon: $globals.icons.diceMultiple,
    text: i18n.t("meal-plan.side"),
    event: "randomSide",
  },
  {
    icon: $globals.icons.diceMultiple,
    text: i18n.t("meal-plan.snack"),
    event: "randomSnack",
  },
  {
    icon: $globals.icons.diceMultiple,
    text: i18n.t("meal-plan.drink"),
    event: "randomDrink",
  },
  {
    icon: $globals.icons.diceMultiple,
    text: i18n.t("meal-plan.dessert"),
    event: "randomDessert",
  },
];
const inlineButtons = [
  {
    icon: $globals.icons.diceMultiple,
    text: i18n.t("meal-plan.random-meal"),
    event: "random",
    children: randomButtons,
  },
];

async function randomMeal(date: Date, type: PlanEntryType) {
  const { data } = await api.mealplans.setRandom({
    date: format(date, "yyyy-MM-dd"),
    endDate: props.endDate ? format(props.endDate, "yyyy-MM-dd") : null,
    entryType: type,
  });

  if (data) {
    props.actions.refreshAll();
  }
}

const dialog = reactive({
  open: false,
  entry: null as PlanEntryOut | null,
  date: null as Date | null,
});

function openDialog() {
  dialog.entry = null;
  dialog.date = props.day;
  dialog.open = true;
}

const bindings = {
  onCreate: openDialog,
  onRandomBreakfast: () => randomMeal(props.day, "breakfast"),
  onRandomLunch: () => randomMeal(props.day, "lunch"),
  onRandomDinner: () => randomMeal(props.day, "dinner"),
  onRandomSide: () => randomMeal(props.day, "side"),
  onRandomSnack: () => randomMeal(props.day, "snack"),
  onRandomDrink: () => randomMeal(props.day, "drink"),
  onRandomDessert: () => randomMeal(props.day, "dessert"),
  onShoppingList: addToList.start,
};
</script>
