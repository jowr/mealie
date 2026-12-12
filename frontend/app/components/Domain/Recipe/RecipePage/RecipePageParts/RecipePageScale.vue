<template>
  <div class="d-flex flex-wrap align-center ga-2 pt-2 pb-3">
    <RecipeUnitSystemButton
      v-if="!isEditMode"
      :recipe="recipe"
    />
    <RecipeScaleEditButton
      v-if="!isEditMode"
      v-model.number="scale"
      :recipe-servings="recipeServings"
      :edit-scale="hasFoodOrUnit && !isEditMode"
    />
    <!-- the weights come from the group's food conversions, which a visitor cannot read -->
    <v-switch
      v-if="!isEditMode && isOwnGroup"
      v-model="showByWeight"
      :label="$t('recipe.show-by-weight')"
      color="primary"
      density="compact"
      hide-details
      data-testid="show-by-weight"
    />
  </div>
</template>

<script setup lang="ts">
import RecipeScaleEditButton from "~/components/Domain/Recipe/RecipeScaleEditButton.vue";
import RecipeUnitSystemButton from "~/components/Domain/Recipe/RecipeUnitSystemButton.vue";
import type { RecipeOut } from "~/lib/api/types/recipe";
import { usePageState } from "~/composables/recipe-page/shared-state";
import { useUnitSystem } from "~/composables/recipes";
import { useLoggedInState } from "~/composables/use-logged-in-state";

const props = defineProps<{ recipe: RecipeOut }>();

const scale = defineModel<number>({ default: 1 });

const { isEditMode } = usePageState(props.recipe.slug);
const { showByWeight } = useUnitSystem();
const { isOwnGroup } = useLoggedInState();

const recipeServings = computed<number>(() => {
  return props.recipe.recipeServings || props.recipe.recipeYieldQuantity || 1;
});

const hasFoodOrUnit = computed(() => {
  if (props.recipe.recipeIngredient) {
    for (const ingredient of props.recipe.recipeIngredient) {
      if (ingredient.food || ingredient.unit) {
        return true;
      }
    }
  }
  return false;
});
</script>
