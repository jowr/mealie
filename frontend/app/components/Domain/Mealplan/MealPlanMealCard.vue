<template>
  <v-card
    variant="outlined"
    :data-testid="`plan-meal-${entry.id}`"
  >
    <MealDialogAddToShoppingList
      v-model="pickerOpen"
      :lists="shoppingLists ?? []"
      :meal-name="entry.meal?.name ?? ''"
      :servings="servings"
      :loading="adding"
      @select="addToList"
    />
    <MealPlanAdjustDialog
      v-model="adjustOpen"
      :entry="entry"
      :meals="meals"
      :actions="actions"
    />

    <div class="d-flex align-start ga-2 pa-3 pb-0">
      <div class="flex-grow-1 min-w-0">
        <NuxtLink
          v-if="entry.meal"
          :to="{ path: `/household/meals/${entry.meal.id}`, query: { planEntryId: entry.id } }"
          class="text-subtitle-1 text-primary text-decoration-none"
        >
          {{ entry.meal.name }}
        </NuxtLink>
        <div class="d-flex flex-wrap align-center ga-2 text-caption text-medium-emphasis">
          {{ $t("meal.servings-count", { count: servings }) }}
          <v-chip
            v-if="hasDayChanges"
            size="x-small"
            color="primary"
          >
            {{ $t("meal.customised") }}
          </v-chip>
        </div>
        <div
          v-if="recipeNames.length"
          class="text-body-2 mt-1"
        >
          {{ recipeNames.join(", ") }}
        </div>
      </div>
      <MealPlanNoteMenu
        @mealplan-remove="actions.deleteOne(entry.id)"
        @mealplan-edit="emit('edit')"
      />
    </div>

    <v-card-actions class="flex-wrap">
      <v-btn
        variant="text"
        :prepend-icon="$globals.icons.edit"
        @click="adjustOpen = true"
      >
        {{ $t("meal-plan.adjust-for-this-day") }}
      </v-btn>
      <v-btn
        variant="text"
        :prepend-icon="$globals.icons.cartCheck"
        :loading="pickerLoading"
        @click="openPicker"
      >
        {{ $t("meal.add-to-list") }}
      </v-btn>
    </v-card-actions>
  </v-card>
</template>

<script setup lang="ts">
import MealDialogAddToShoppingList from "~/components/Domain/Meal/MealDialogAddToShoppingList.vue";
import MealPlanAdjustDialog from "~/components/Domain/Mealplan/MealPlanAdjustDialog.vue";
import MealPlanNoteMenu from "~/components/Domain/Mealplan/MealPlanNoteMenu.vue";
import { useAddMealToShoppingList } from "~/composables/meals/use-add-meal-to-shopping-list";
import type { useMealplans } from "~/composables/use-group-mealplan";
import { recipeNames as recipeNamesOf } from "~/composables/use-meals";
import type { MealOut } from "~/lib/api/types/household";
import type { PlanEntryOut } from "~/lib/api/types/meal-plan";

/** A planned meal in the day view: its servings and recipes, and what can be done with it for this day. */
const props = defineProps<{
  entry: PlanEntryOut;
  /** Every meal of the household; the entry carries only the summary of its own */
  meals: MealOut[];
  actions: ReturnType<typeof useMealplans>["actions"];
}>();

const emit = defineEmits<{
  edit: [];
}>();

const adjustOpen = ref(false);

const servings = computed(() => props.entry.mealServings ?? props.entry.meal?.servings ?? 1);
const recipeNames = computed(() => {
  const meal = props.meals.find(candidate => candidate.id === props.entry.mealId);
  return meal ? recipeNamesOf(meal) : [];
});
const hasDayChanges = computed(() => Object.keys(props.entry.mealChanges ?? {}).length > 0);

const { shoppingLists, pickerOpen, adding, pickList, addToList } = useAddMealToShoppingList();
const pickerLoading = ref(false);

async function openPicker() {
  if (!props.entry.mealId) {
    return;
  }
  pickerLoading.value = true;
  await pickList({ mealId: props.entry.mealId, servings: servings.value, planEntryId: props.entry.id });
  pickerLoading.value = false;
}
</script>

<style scoped>
.min-w-0 {
  min-width: 0;
}
</style>
