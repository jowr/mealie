<template>
  <BaseDialog
    v-model="open"
    :title="$t('meal.customise-recipe', { name: recipeName })"
    :icon="$globals.icons.edit"
    :submit-text="$t('general.save')"
    width="760"
    can-submit
    :submit-disabled="hasInvalidRows"
    disable-submit-on-enter
    @submit="save"
  >
    <v-card-text>
      <p class="text-body-2 text-medium-emphasis mb-4">
        {{ hint ?? $t("meal.customise-hint") }}
      </p>

      <v-card
        v-for="row in existingRows"
        :key="row.key"
        variant="outlined"
        class="pa-3 mb-2"
        :data-testid="`change-row-${row.key}`"
      >
        <div class="d-flex flex-wrap align-center ga-2">
          <div class="flex-grow-1">
            <span
              class="font-weight-medium"
              :class="{ 'text-decoration-line-through text-medium-emphasis': row.removed }"
            >
              {{ rowTitle(row) }}
            </span>
            <v-chip
              v-if="row.removed"
              size="x-small"
              color="error"
              class="ml-2"
            >
              {{ $t("meal.removed") }}
            </v-chip>
            <v-chip
              v-else-if="isTouched(row)"
              size="x-small"
              color="primary"
              class="ml-2"
            >
              {{ $t("meal.changed") }}
            </v-chip>
            <div
              v-if="swappedFrom(row)"
              class="text-caption text-medium-emphasis"
            >
              {{ $t("meal.instead-of", { name: swappedFrom(row) }) }}
            </div>
          </div>
          <v-btn
            v-if="!row.removed"
            size="small"
            variant="text"
            :prepend-icon="$globals.icons.swapHorizontal"
            @click="toggleSwap(row.key)"
          >
            {{ $t("meal.swap") }}
          </v-btn>
          <v-btn
            size="small"
            variant="text"
            :color="row.removed ? undefined : 'error'"
            :prepend-icon="row.removed ? $globals.icons.undo : $globals.icons.delete"
            @click="row.removed = !row.removed"
          >
            {{ row.removed ? $t("meal.restore") : $t("meal.remove") }}
          </v-btn>
        </div>

        <template v-if="!row.removed">
          <v-autocomplete
            v-if="swapping.has(row.key)"
            :model-value="row.foodId"
            :items="foods"
            item-title="name"
            item-value="id"
            :custom-filter="normalizeFilter"
            :label="$t('meal.swap-for')"
            class="mt-2"
            variant="outlined"
            density="compact"
            autofocus
            hide-details
            @update:model-value="swapTo(row, $event)"
          />
          <div class="d-flex ga-2 mt-2">
            <v-number-input
              v-model="row.quantity"
              :label="$t('recipe.quantity')"
              class="quantity-field"
              variant="outlined"
              density="compact"
              control-variant="hidden"
              :precision="null"
              :min="0"
              :error="isInvalid(row)"
              hide-details
            />
            <!-- a change cannot clear a unit the recipe has, so only a line without one offers to -->
            <v-autocomplete
              v-model="row.unitId"
              :items="units"
              item-title="name"
              item-value="id"
              :custom-filter="normalizeFilter"
              :label="$t('recipe.unit')"
              class="flex-grow-1"
              variant="outlined"
              density="compact"
              :clearable="!row.base?.unitId"
              hide-details
            />
          </div>
        </template>
      </v-card>

      <v-card
        v-for="row in addedRows"
        :key="row.key"
        variant="outlined"
        color="primary"
        class="pa-3 mb-2"
        :data-testid="`added-row-${row.key}`"
      >
        <div class="d-flex align-center ga-2 mb-2">
          <v-chip
            size="x-small"
            color="primary"
          >
            {{ $t("meal.added") }}
          </v-chip>
          <v-spacer />
          <v-btn
            size="small"
            variant="text"
            color="error"
            :prepend-icon="$globals.icons.delete"
            @click="deleteAdded(row.key)"
          >
            {{ $t("general.delete") }}
          </v-btn>
        </div>
        <MealFoodFields
          :model-value="row"
          :quantity-error="isInvalid(row)"
        />
      </v-card>

      <div class="d-flex flex-wrap ga-2 mt-3">
        <v-btn
          variant="tonal"
          color="primary"
          :prepend-icon="$globals.icons.createAlt"
          @click="addIngredient"
        >
          {{ $t("meal.add-ingredient") }}
        </v-btn>
        <v-btn
          variant="text"
          :prepend-icon="$globals.icons.undo"
          :disabled="!hasChanges"
          @click="reset"
        >
          {{ $t("general.reset") }}
        </v-btn>
      </div>

      <div
        v-if="stale.length"
        class="mt-6"
      >
        <div class="text-subtitle-1">
          {{ $t("meal.stale-changes") }}
        </div>
        <p class="text-body-2 text-medium-emphasis mb-2">
          {{ $t("meal.stale-changes-hint") }}
        </p>
        <v-list
          density="compact"
          class="py-0"
        >
          <v-list-item
            v-for="change in stale"
            :key="change.id"
            :title="staleTitle(change)"
          >
            <template #append>
              <v-btn
                size="small"
                variant="text"
                @click="discard(change)"
              >
                {{ $t("meal.discard") }}
              </v-btn>
            </template>
          </v-list-item>
        </v-list>
      </div>
    </v-card-text>
  </BaseDialog>
</template>

<script setup lang="ts">
import MealFoodFields from "./MealFoodFields.vue";
import { buildRows, isInvalid, isTouched, newAddedRow, toChanges } from "~/composables/meals/use-meal-changes";
import type { ChangeRow } from "~/composables/meals/use-meal-changes";
import { useFoodStore, useUnitStore } from "~/composables/store";
import { normalizeFilter } from "~/composables/use-utils";
import type { MealChange, RecipeIngredient } from "~/lib/api/types/household";

/**
 * Edits the changes one layer makes to the ingredients of a recipe: the meal's own, or a planned day's.
 * It works on a copy and only hands the new list of changes over on Save.
 */
interface Props {
  recipeName: string;
  ingredients: RecipeIngredient[];
  /** Changes of the layer below; applied, shown, and not editable */
  baseChanges?: MealChange[];
  /** The changes of the layer being edited */
  changes: MealChange[];
  /** Ids of changes the server could not apply */
  staleIds?: string[];
  /** Replaces the line under the title, for a layer that is not the meal's own */
  hint?: string;
}
const props = withDefaults(defineProps<Props>(), {
  baseChanges: () => [],
  staleIds: () => [],
});

const emit = defineEmits<{
  save: [changes: MealChange[]];
}>();

const open = defineModel<boolean>({ required: true });

const i18n = useI18n();
const { store: foods } = useFoodStore();
const { store: units } = useUnitStore();

const rows = ref<ChangeRow[]>([]);
const stale = ref<MealChange[]>([]);
const swapping = ref(new Set<string>());

function load(changes: MealChange[]) {
  const built = buildRows(props.ingredients, props.baseChanges, changes, props.staleIds);
  rows.value = built.rows;
  stale.value = built.stale;
  swapping.value = new Set();
}

// a copy is made each time the dialog opens, so closing without saving drops the edits
watch(open, (isOpen) => {
  if (isOpen) {
    load(props.changes);
  }
}, { immediate: true });

const existingRows = computed(() => rows.value.filter(row => !row.added));
const addedRows = computed(() => rows.value.filter(row => row.added));
const hasInvalidRows = computed(() => rows.value.some(isInvalid));
const hasChanges = computed(() => rows.value.some(isTouched) || stale.value.length > 0);

function foodName(foodId: string | null) {
  return foods.value.find(food => food.id === foodId)?.name ?? "";
}

function rowTitle(row: ChangeRow) {
  return foodName(row.foodId) || row.label || row.note;
}

function swappedFrom(row: ChangeRow) {
  return row.base?.foodId && row.foodId !== row.base.foodId ? foodName(row.base.foodId) : "";
}

function staleTitle(change: MealChange) {
  const food = foodName(change.foodId ?? null);
  return food ? `${i18n.t(`meal.op-${change.op}`)}: ${food}` : i18n.t(`meal.op-${change.op}`);
}

function toggleSwap(key: string) {
  const next = new Set(swapping.value);
  if (!next.delete(key)) {
    next.add(key);
  }
  swapping.value = next;
}

function swapTo(row: ChangeRow, foodId: string | null) {
  if (foodId) {
    row.foodId = foodId;
  }
  toggleSwap(row.key);
}

function addIngredient() {
  rows.value.push(newAddedRow());
}

function deleteAdded(key: string) {
  rows.value = rows.value.filter(row => row.key !== key);
}

function discard(change: MealChange) {
  stale.value = stale.value.filter(candidate => candidate !== change);
}

function reset() {
  load([]);
}

function save() {
  emit("save", [...toChanges(rows.value), ...stale.value]);
}
</script>

<style scoped>
.quantity-field {
  flex: 0 1 8rem;
}
</style>
