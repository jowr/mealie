<template>
  <v-container
    v-if="expanded"
    class="narrow-container"
  >
    <MealDialogAddToShoppingList
      v-model="pickerOpen"
      :lists="shoppingLists ?? []"
      :meal-name="expanded.meal.name"
      :servings="servings ?? expanded.servings"
      :loading="adding"
      @select="addToList"
    />

    <BasePageTitle>
      <template #title>
        {{ expanded.meal.name }}
      </template>
      {{ expanded.meal.description }}
    </BasePageTitle>

    <div class="d-flex flex-wrap align-center justify-center ga-3 my-4">
      <v-number-input
        v-model="servings"
        :label="$t('recipe.servings')"
        control-variant="split"
        variant="outlined"
        density="compact"
        :precision="null"
        :min="0.25"
        :step="1"
        hide-details
        style="max-width: 12rem"
        data-testid="meal-servings"
      />
      <v-btn
        variant="tonal"
        :prepend-icon="$globals.icons.edit"
        :to="`/household/meals/${mealId}/edit`"
      >
        {{ $t("general.edit") }}
      </v-btn>
      <v-btn
        color="primary"
        :prepend-icon="$globals.icons.cartCheck"
        :loading="pickerLoading"
        @click="openPicker"
      >
        {{ $t("meal.add-to-list") }}
      </v-btn>
    </div>
    <v-divider class="mb-4" />

    <section
      v-for="entry in expanded.recipes"
      :key="entry.mealItemId"
      class="mb-8"
    >
      <div class="d-flex flex-wrap align-center ga-2">
        <h3 class="text-h6">
          <NuxtLink
            :to="`/g/${groupSlug}/r/${entry.recipe.slug}`"
            class="text-primary"
          >
            {{ entry.recipe.name }}
          </NuxtLink>
        </h3>
        <v-chip size="small">
          {{ $t("meal.scale") }} {{ roundScale(entry.scale) }}
        </v-chip>
      </div>

      <v-list class="py-0 mt-2">
        <v-list-item
          v-for="ingredient in entry.ingredients"
          :key="ingredient.referenceId"
          density="compact"
          class="px-0"
        >
          <div class="d-flex flex-wrap align-center ga-2">
            <RecipeIngredientListItem
              :ingredient="ingredient"
              :scale="entry.scale"
            />
            <v-chip
              v-if="stateOf(entry, ingredient)"
              size="x-small"
              color="primary"
            >
              {{ stateOf(entry, ingredient) === "added" ? $t("meal.added") : $t("meal.changed") }}
            </v-chip>
          </div>
        </v-list-item>
        <v-list-item
          v-for="ingredient in entry.removedIngredients"
          :key="`removed-${ingredient.referenceId}`"
          density="compact"
          class="px-0 text-medium-emphasis"
        >
          <div class="d-flex flex-wrap align-center ga-2">
            <RecipeIngredientListItem
              class="text-decoration-line-through"
              :ingredient="ingredient"
              :scale="entry.scale"
            />
            <v-chip
              size="x-small"
              color="error"
            >
              {{ $t("meal.removed") }}
            </v-chip>
          </div>
        </v-list-item>
      </v-list>

      <ol
        v-if="stepsOf(entry).length"
        class="steps mt-4"
      >
        <li
          v-for="(step, index) in stepsOf(entry)"
          :key="step.id ?? index"
          class="mb-3"
        >
          <div
            v-if="step.title"
            class="font-weight-bold"
          >
            {{ step.title }}
          </div>
          <SafeMarkdown :source="step.text" />
        </li>
      </ol>
    </section>

    <section
      v-if="expanded.foods.length"
      class="mb-8"
    >
      <h3 class="text-h6">
        {{ $t("meal.other-foods") }}
      </h3>
      <v-list class="py-0 mt-2">
        <v-list-item
          v-for="food in expanded.foods"
          :key="food.mealItemId"
          density="compact"
          class="px-0"
        >
          <RecipeIngredientListItem :ingredient="{ quantity: food.quantity, unit: food.unit, food: food.food, note: food.note }" />
        </v-list-item>
      </v-list>
    </section>

    <section v-if="expanded.notes.length">
      <h3 class="text-h6">
        {{ $t("recipe.notes") }}
      </h3>
      <p
        v-for="(note, index) in expanded.notes"
        :key="index"
        class="mt-2"
      >
        {{ note }}
      </p>
    </section>
  </v-container>
</template>

<script setup lang="ts">
import { watchDebounced } from "@vueuse/core";
import MealDialogAddToShoppingList from "~/components/Domain/Meal/MealDialogAddToShoppingList.vue";
import RecipeIngredientListItem from "~/components/Domain/Recipe/RecipeIngredientListItem.vue";
import { useUserApi } from "~/composables/api";
import { alert } from "~/composables/use-toast";
import { useAddMealToShoppingList } from "~/composables/meals/use-add-meal-to-shopping-list";
import type { MealExpanded, MealExpandedRecipe, RecipeIngredient } from "~/lib/api/types/household";
import type { RecipeOut } from "~/lib/api/types/recipe";

definePageMeta({
  middleware: ["auth"],
});

const route = useRoute();
const auth = useMealieAuth();
const api = useUserApi();
const i18n = useI18n();

const mealId = route.params.id as string;
const planEntryId = route.query.planEntryId ? Number(route.query.planEntryId) : undefined;
const groupSlug = computed(() => auth.user.value?.groupSlug ?? "");

const expanded = ref<MealExpanded | null>(null);
const servings = ref<number | null>(null);
// the recipes themselves, for their steps; the expanded meal carries only a summary
const recipes = ref(new Map<string, RecipeOut>());

useSeoMeta({
  title: computed(() => expanded.value?.meal.name ?? ""),
});

// the servings field sends a request per change, so only the newest answer may be shown
let latestRequest = 0;

async function load() {
  const request = ++latestRequest;
  const { data } = await api.meals.getExpanded(mealId, { servings: servings.value ?? undefined, planEntryId });
  if (request !== latestRequest) {
    return;
  }
  if (!data) {
    alert.error(i18n.t("meal.meal-load-failed"));
    return;
  }
  expanded.value = data;
  // only the first answer sets the field: a later one could overwrite what was typed meanwhile
  servings.value ??= data.servings;

  await Promise.all(data.recipes
    .filter(entry => !recipes.value.has(entry.recipe.slug))
    .map(async (entry) => {
      const { data: recipe } = await api.recipes.getOne(entry.recipe.slug);
      if (recipe) {
        recipes.value.set(entry.recipe.slug, recipe);
      }
    }));
}
load();

watchDebounced(servings, (value) => {
  if (value && value !== expanded.value?.servings) {
    load();
  }
}, { debounce: 400 });

function stepsOf(entry: MealExpandedRecipe) {
  return recipes.value.get(entry.recipe.slug)?.recipeInstructions ?? [];
}

function stateOf(entry: MealExpandedRecipe, ingredient: RecipeIngredient) {
  return ingredient.referenceId ? entry.ingredientStates[ingredient.referenceId] : undefined;
}

function roundScale(scale: number) {
  return Number(scale.toFixed(2));
}

const { shoppingLists, pickerOpen, adding, pickList, addToList } = useAddMealToShoppingList();
const pickerLoading = ref(false);

async function openPicker() {
  pickerLoading.value = true;
  await pickList({ mealId, servings: servings.value ?? expanded.value?.servings ?? 1, planEntryId });
  pickerLoading.value = false;
}
</script>

<style scoped>
.steps {
  padding-left: 1.5rem;
}
</style>
