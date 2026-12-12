<template>
  <v-card
    variant="outlined"
    class="mb-2"
    :data-testid="`meal-item-${item.itemType}`"
  >
    <div class="d-flex align-start ga-2 pa-3">
      <v-icon
        class="handle mt-2"
        size="large"
        style="cursor: grab; touch-action: none"
      >
        {{ $globals.icons.arrowUpDown }}
      </v-icon>

      <div class="flex-grow-1 min-w-0">
        <template v-if="item.itemType === 'recipe' || item.itemType === 'meal'">
          <div class="d-flex flex-wrap align-center ga-2">
            <v-icon size="small">
              {{ item.itemType === "recipe" ? $globals.icons.silverwareForkKnife : $globals.icons.bowlMixOutline }}
            </v-icon>
            <span class="text-subtitle-1">{{ item.recipe?.name ?? item.childMeal?.name }}</span>
            <v-chip
              v-if="item.changes.length"
              size="x-small"
              color="primary"
            >
              {{ $t("meal.customised") }}
            </v-chip>
          </div>
          <div class="d-flex flex-wrap align-center ga-2 mt-2">
            <v-number-input
              v-model="item.scale"
              :label="$t('meal.scale')"
              class="scale-field"
              variant="outlined"
              density="compact"
              control-variant="hidden"
              :precision="null"
              :min="0"
              hide-details
            />
            <v-btn
              v-if="item.itemType === 'recipe'"
              variant="tonal"
              size="small"
              :loading="loadingRecipe"
              :prepend-icon="$globals.icons.edit"
              @click="openChanges"
            >
              {{ $t("meal.customise") }}
            </v-btn>
          </div>
        </template>

        <MealFoodFields
          v-else-if="item.itemType === 'food'"
          v-model="item"
          :autofocus="!item.foodId"
        />

        <v-textarea
          v-else
          v-model="item.note"
          :label="$t('meal.note-text')"
          variant="outlined"
          density="compact"
          rows="2"
          auto-grow
          hide-details
          :autofocus="!item.note"
        />
      </div>

      <div class="d-flex flex-column">
        <v-btn
          icon
          size="small"
          variant="text"
          :disabled="first"
          :aria-label="$t('meal.move-up')"
          @click="emit('move-up')"
        >
          <v-icon>{{ $globals.icons.arrowUp }}</v-icon>
        </v-btn>
        <v-btn
          icon
          size="small"
          variant="text"
          :disabled="last"
          :aria-label="$t('meal.move-down')"
          @click="emit('move-down')"
        >
          <v-icon>{{ $globals.icons.arrowDown }}</v-icon>
        </v-btn>
        <v-btn
          icon
          size="small"
          variant="text"
          color="error"
          :aria-label="$t('general.delete')"
          @click="emit('delete')"
        >
          <v-icon>{{ $globals.icons.delete }}</v-icon>
        </v-btn>
      </div>
    </div>

    <MealRecipeChangesDialog
      v-if="item.recipe"
      v-model="changesDialog"
      :recipe-name="item.recipe.name"
      :ingredients="ingredients"
      :changes="item.changes"
      :stale-ids="staleIds"
      @save="item.changes = $event"
    />
  </v-card>
</template>

<script setup lang="ts">
import MealFoodFields from "./MealFoodFields.vue";
import MealRecipeChangesDialog from "./MealRecipeChangesDialog.vue";
import { useUserApi } from "~/composables/api";
import type { MealItemDraft } from "~/composables/meals/use-meal-items";
import type { RecipeIngredient } from "~/lib/api/types/household";

/** One item of the meal editor, with the fields of its type, the order buttons and, for a recipe, its changes. */
const item = defineModel<MealItemDraft>({ required: true });

defineProps<{
  first?: boolean;
  last?: boolean;
  /** Ids of this item's changes the server reported as stale */
  staleIds?: string[];
}>();

const emit = defineEmits<{
  "move-up": [];
  "move-down": [];
  "delete": [];
}>();

const api = useUserApi();
const changesDialog = ref(false);
const ingredients = ref<RecipeIngredient[]>([]);
const loadingRecipe = ref(false);

// the recipe list carries no ingredients, so they are fetched when the dialog is asked for
async function openChanges() {
  if (!item.value.recipe) {
    return;
  }
  loadingRecipe.value = true;
  const { data } = await api.recipes.getOne(item.value.recipe.slug);
  loadingRecipe.value = false;
  if (data) {
    ingredients.value = data.recipeIngredient ?? [];
    changesDialog.value = true;
  }
}
</script>

<style scoped>
.scale-field {
  flex: 0 1 8rem;
}
.min-w-0 {
  min-width: 0;
}
</style>
