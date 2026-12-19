<template>
  <BaseDialog
    v-model="open"
    bottom-sheet
    :title="$t('meal.add-to-list')"
    :icon="$globals.icons.cartCheck"
  >
    <v-card-text>
      <p class="mb-3">
        {{ text ?? $t("meal.add-to-list-servings", { name: mealName, count: servings }) }}
      </p>
      <p
        v-if="!lists.length"
        class="text-medium-emphasis"
      >
        {{ $t("shopping-list.no-shopping-lists-found") }}
      </p>
      <v-card
        v-for="list in lists"
        :key="list.id"
        hover
        class="my-2 left-border"
        :disabled="loading"
        @click="emit('select', list)"
      >
        <v-card-title class="py-2">
          {{ list.name }}
        </v-card-title>
      </v-card>
    </v-card-text>
  </BaseDialog>
</template>

<script setup lang="ts">
import type { ShoppingListSummary } from "~/lib/api/types/household";

/**
 * The list picker of "Add to Shopping List" for a meal; see useAddMealToShoppingList.
 * `text` replaces the line about the meal, for a pick that covers several meals.
 */
defineProps<{
  lists: ShoppingListSummary[];
  mealName?: string;
  servings?: number;
  text?: string;
  loading?: boolean;
}>();

const emit = defineEmits<{
  select: [list: ShoppingListSummary];
}>();

const open = defineModel<boolean>({ required: true });
</script>
