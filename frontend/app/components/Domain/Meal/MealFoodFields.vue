<template>
  <div class="d-flex flex-wrap ga-2">
    <v-autocomplete
      v-model="model.foodId"
      :items="foods"
      item-title="name"
      item-value="id"
      :custom-filter="normalizeFilter"
      :label="$t('shopping-list.food')"
      class="food-field"
      variant="outlined"
      density="compact"
      hide-details
      :autofocus="autofocus"
    />
    <v-number-input
      v-model="model.quantity"
      :label="$t('recipe.quantity')"
      class="quantity-field"
      variant="outlined"
      density="compact"
      control-variant="hidden"
      :precision="null"
      :min="0"
      :error="quantityError"
      hide-details
    />
    <v-autocomplete
      v-model="model.unitId"
      :items="units"
      item-title="name"
      item-value="id"
      :custom-filter="normalizeFilter"
      :label="$t('recipe.unit')"
      class="unit-field"
      variant="outlined"
      density="compact"
      clearable
      hide-details
    />
    <v-text-field
      v-model="model.note"
      :label="$t('recipe.note')"
      class="note-field"
      variant="outlined"
      density="compact"
      hide-details
    />
  </div>
</template>

<script setup lang="ts">
import type { IngredientFields } from "~/composables/meals/use-meal-changes";
import { useFoodStore, useUnitStore } from "~/composables/store";
import { normalizeFilter } from "~/composables/use-utils";

/** Food, quantity, unit and note of one line; the food and unit come from the household's own lists. */
const model = defineModel<IngredientFields>({ required: true });

defineProps<{ autofocus?: boolean; quantityError?: boolean }>();

const { store: foods } = useFoodStore();
const { store: units } = useUnitStore();
</script>

<style scoped>
.food-field {
  flex: 3 1 12rem;
}
.quantity-field {
  flex: 0 1 7rem;
}
.unit-field {
  flex: 2 1 9rem;
}
.note-field {
  flex: 1 1 100%;
}
</style>
