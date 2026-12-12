<template>
  <BaseDialog
    v-model="open"
    :title="$t('meal-plan.adjust-for-this-day')"
    :icon="$globals.icons.edit"
    :cancel-text="$t('general.close')"
    width="560"
  >
    <v-card-text>
      <p class="text-body-2 text-medium-emphasis mb-4">
        {{ $t("meal-plan.adjust-for-this-day-hint", { name: entry.meal?.name ?? "" }) }}
      </p>

      <v-alert
        v-if="expanded?.unmatchedChangeItemIds.length"
        type="warning"
        variant="tonal"
        density="compact"
        class="mb-4"
        data-testid="unmatched-changes"
      >
        {{ $t("meal-plan.day-changes-no-longer-match") }}
        <template #append>
          <v-btn
            size="small"
            variant="text"
            @click="removeUnmatched"
          >
            {{ $t("meal.discard") }}
          </v-btn>
        </template>
      </v-alert>

      <p
        v-if="expanded && !expanded.recipes.length"
        class="text-medium-emphasis"
      >
        {{ $t("meal-plan.no-recipes-to-adjust") }}
      </p>

      <v-card
        v-for="item in expanded?.recipes ?? []"
        :key="item.mealItemId"
        variant="outlined"
        class="pa-3 mb-2"
        :data-testid="`adjust-recipe-${item.recipe.name}`"
      >
        <div class="d-flex flex-wrap align-center ga-2">
          <span class="text-subtitle-1 flex-grow-1">{{ item.recipe.name }}</span>
          <v-chip
            v-if="dayChangesOf({ mealChanges: local }, item.mealItemId).length"
            size="x-small"
            color="primary"
          >
            {{ $t("meal.changed") }}
          </v-chip>
          <v-btn
            size="small"
            variant="tonal"
            :loading="loadingId === item.mealItemId"
            :prepend-icon="$globals.icons.edit"
            @click="openChanges(item)"
          >
            {{ $t("meal.customise") }}
          </v-btn>
        </div>
      </v-card>
    </v-card-text>

    <MealRecipeChangesDialog
      v-if="editing"
      :key="editing.item.mealItemId"
      v-model="changesOpen"
      :recipe-name="editing.item.recipe.name"
      :ingredients="editing.ingredients"
      :base-changes="mealChangesByItem(meals).get(editing.item.mealItemId) ?? []"
      :changes="dayChangesOf({ mealChanges: local }, editing.item.mealItemId)"
      :stale-ids="editing.item.staleChanges.flatMap(change => change.id ?? [])"
      :hint="$t('meal-plan.adjust-for-this-day-recipe-hint')"
      @save="saveChanges"
    />
  </BaseDialog>
</template>

<script setup lang="ts">
import MealRecipeChangesDialog from "~/components/Domain/Meal/MealRecipeChangesDialog.vue";
import { useUserApi } from "~/composables/api";
import { dayChangesOf, mealChangesByItem, withDayChanges, withoutDayChanges } from "~/composables/meals/use-plan-entry-changes";
import type { useMealplans } from "~/composables/use-group-mealplan";
import type { MealChange, MealExpanded, MealExpandedRecipe, MealOut, RecipeIngredient } from "~/lib/api/types/household";
import type { PlanEntryOut } from "~/lib/api/types/meal-plan";

/**
 * Lists the recipes of a planned meal and lets each be changed for this day only.
 * The day's changes are saved on the plan entry; the meal itself is not touched.
 */
const props = defineProps<{
  entry: PlanEntryOut;
  /** Every meal of the household, for the meal's own changes (also those of child meals) */
  meals: MealOut[];
  actions: ReturnType<typeof useMealplans>["actions"];
}>();

const open = defineModel<boolean>({ required: true });

const api = useUserApi();

const expanded = ref<MealExpanded | null>(null);
// a working copy, so the next save builds on the last one before the planner has reloaded the entry
const local = ref<PlanEntryOut["mealChanges"]>(null);
const editing = ref<{ item: MealExpandedRecipe; ingredients: RecipeIngredient[] } | null>(null);
const changesOpen = ref(false);
const loadingId = ref<string | null>(null);

async function load() {
  if (!props.entry.mealId) {
    return;
  }
  const { data } = await api.meals.getExpanded(props.entry.mealId, { planEntryId: props.entry.id });
  expanded.value = data ?? null;
}

watch(open, (isOpen) => {
  if (isOpen) {
    local.value = props.entry.mealChanges;
    expanded.value = null;
    load();
  }
});

// the recipe list carries no ingredients, so they are fetched when a recipe is picked
async function openChanges(item: MealExpandedRecipe) {
  loadingId.value = item.mealItemId;
  const { data } = await api.recipes.getOne(item.recipe.slug);
  loadingId.value = null;
  if (data) {
    editing.value = { item, ingredients: data.recipeIngredient ?? [] };
    changesOpen.value = true;
  }
}

async function store(mealChanges: PlanEntryOut["mealChanges"]) {
  const previous = local.value;
  local.value = mealChanges;
  const saved = await props.actions.updateOne({ ...props.entry, mealChanges });
  if (!saved) {
    // the server never got the changes, so do not keep showing them
    local.value = previous;
    return;
  }
  await load();
}

function saveChanges(changes: MealChange[]) {
  if (editing.value) {
    return store(withDayChanges({ mealChanges: local.value }, editing.value.item.mealItemId, changes));
  }
}

function removeUnmatched() {
  return store(withoutDayChanges({ mealChanges: local.value }, expanded.value?.unmatchedChangeItemIds ?? []));
}
</script>
