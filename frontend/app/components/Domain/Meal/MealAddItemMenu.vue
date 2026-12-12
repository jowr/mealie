<template>
  <div>
    <v-menu>
      <template #activator="{ props: menuProps }">
        <v-btn
          v-bind="menuProps"
          color="primary"
          :prepend-icon="$globals.icons.createAlt"
        >
          {{ $t("meal.add-item") }}
        </v-btn>
      </template>
      <v-list>
        <v-list-item
          :prepend-icon="$globals.icons.silverwareForkKnife"
          :title="$t('general.recipe')"
          @click="recipeDialog = true"
        />
        <v-list-item
          :prepend-icon="$globals.icons.foods"
          :title="$t('shopping-list.food')"
          @click="emit('add', newItemDraft('food'))"
        />
        <v-list-item
          :prepend-icon="$globals.icons.noteTextOutline"
          :title="$t('recipe.note')"
          @click="emit('add', newItemDraft('note'))"
        />
        <v-list-item
          :prepend-icon="$globals.icons.bowlMixOutline"
          :title="$t('meal.meal')"
          @click="mealDialog = true"
        />
      </v-list>
    </v-menu>

    <BaseDialog
      v-model="recipeDialog"
      :title="$t('meal.pick-recipe')"
      :icon="$globals.icons.silverwareForkKnife"
      :submit-text="$t('general.add')"
      :submit-disabled="!recipe"
      width="800"
      can-submit
      disable-submit-on-enter
      @submit="addRecipe"
    >
      <v-card-text>
        <RecipeSelector
          ref="selector"
          v-model="recipe"
          height="60vh"
        />
      </v-card-text>
    </BaseDialog>

    <BaseDialog
      v-model="mealDialog"
      :title="$t('meal.pick-meal')"
      :icon="$globals.icons.bowlMixOutline"
      :submit-text="$t('general.add')"
      :submit-disabled="!childMeal"
      can-submit
      disable-submit-on-enter
      @submit="addMeal"
    >
      <v-card-text>
        <v-autocomplete
          v-model="childMeal"
          :items="meals"
          item-title="name"
          item-value="id"
          return-object
          :custom-filter="normalizeFilter"
          :label="$t('meal.meal')"
          :no-data-text="$t('meal.no-other-meals')"
          variant="outlined"
          hide-details
        />
      </v-card-text>
    </BaseDialog>
  </div>
</template>

<script setup lang="ts">
import RecipeSelector from "~/components/Domain/Recipe/RecipeSelector.vue";
import { newItemDraft } from "~/composables/meals/use-meal-items";
import type { MealItemDraft } from "~/composables/meals/use-meal-items";
import { normalizeFilter } from "~/composables/use-utils";
import type { MealSummary } from "~/lib/api/types/household";
import type { RecipeSummary } from "~/lib/api/types/recipe";

/** The "Add Item" button of the meal editor: a menu of the four item types and the pickers two of them need. */
defineProps<{
  /** The meals that may be added; the caller leaves out the meal being edited */
  meals: MealSummary[];
}>();

const emit = defineEmits<{
  add: [item: MealItemDraft];
}>();

const recipeDialog = ref(false);
const mealDialog = ref(false);
const selector = ref<InstanceType<typeof RecipeSelector> | null>(null);
const recipe = ref<RecipeSummary | null>(null);
const childMeal = ref<MealSummary | null>(null);

function addRecipe() {
  if (recipe.value) {
    emit("add", newItemDraft("recipe", { recipe: recipe.value }));
  }
  recipe.value = null;
  selector.value?.reset();
}

function addMeal() {
  if (childMeal.value) {
    emit("add", newItemDraft("meal", { childMeal: childMeal.value }));
  }
  childMeal.value = null;
}
</script>
