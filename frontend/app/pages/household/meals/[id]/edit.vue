<template>
  <v-container
    v-if="ready"
    class="narrow-container"
  >
    <BasePageTitle divider>
      <template #title>
        {{ isNew ? $t("meal.create-meal") : $t("meal.edit-meal") }}
      </template>
    </BasePageTitle>

    <v-text-field
      v-model="name"
      :label="$t('meal.meal-name')"
      variant="outlined"
      density="compact"
      :rules="[validators.required]"
      autofocus
    />
    <v-textarea
      v-model="description"
      :label="$t('recipe.description')"
      variant="outlined"
      density="compact"
      rows="2"
      auto-grow
    />
    <v-number-input
      v-model="servings"
      :label="$t('recipe.servings')"
      :hint="$t('meal.servings-hint')"
      persistent-hint
      variant="outlined"
      density="compact"
      :precision="null"
      :min="0.25"
      class="mb-6"
    />

    <div class="d-flex align-center mb-3">
      <h3 class="text-h6">
        {{ $t("meal.items") }}
      </h3>
      <v-spacer />
      <MealAddItemMenu
        :meals="otherMeals"
        @add="items.push($event)"
      />
    </div>

    <p
      v-if="!items.length"
      class="text-medium-emphasis"
    >
      {{ $t("meal.no-items") }}
    </p>

    <VueDraggable
      v-model="items"
      handle=".handle"
      :delay="250"
      :delay-on-touch-only="true"
      :animation="200"
      ghost-class="ghost"
    >
      <MealItemRow
        v-for="(item, index) in items"
        :key="item.key"
        v-model="items[index]"
        :first="index === 0"
        :last="index === items.length - 1"
        :stale-ids="staleIdsByItem.get(item.id ?? '') ?? []"
        @move-up="move(index, -1)"
        @move-down="move(index, 1)"
        @delete="items.splice(index, 1)"
      />
    </VueDraggable>

    <v-alert
      v-if="items.some(candidate => !isComplete(candidate))"
      type="info"
      variant="tonal"
      density="compact"
      class="mt-3"
    >
      {{ $t("meal.incomplete-items") }}
    </v-alert>

    <div class="d-flex justify-end ga-2 mt-6">
      <BaseButton
        cancel
        :to="isNew ? '/household/meals' : `/household/meals/${mealId}`"
      />
      <BaseButton
        save
        :disabled="!canSave"
        :loading="saving"
        @click="save"
      />
    </div>
  </v-container>
</template>

<script setup lang="ts">
import { VueDraggable } from "vue-draggable-plus";
import MealAddItemMenu from "~/components/Domain/Meal/MealAddItemMenu.vue";
import MealItemRow from "~/components/Domain/Meal/MealItemRow.vue";
import { useUserApi } from "~/composables/api";
import { isComplete, toDraft, toPayload } from "~/composables/meals/use-meal-items";
import type { MealItemDraft } from "~/composables/meals/use-meal-items";
import { useMeals } from "~/composables/use-meals";
import { validators } from "~/composables/use-validators";
import type { MealUpdate } from "~/lib/api/types/household";

definePageMeta({
  middleware: ["auth"],
});

const i18n = useI18n();
const route = useRoute();
const router = useRouter();
const api = useUserApi();

const mealId = route.params.id as string;
const isNew = mealId === "new";

useSeoMeta({
  title: isNew ? i18n.t("meal.create-meal") : i18n.t("meal.edit-meal"),
});

const ready = ref(false);
const saving = ref(false);
const name = ref("");
const description = ref("");
const servings = ref<number | null>(4);
const items = ref<MealItemDraft[]>([]);
// changes the server could not apply, by meal item id; each item's dialog lists them for discarding
const staleIdsByItem = ref(new Map<string, string[]>());

// a meal cannot contain itself; the server also checks this, deeper levels included
const { meals: allMeals, refresh: refreshMeals } = useMeals();
const otherMeals = computed(() => allMeals.value.filter(meal => meal.id !== mealId));

const canSave = computed(() =>
  !!name.value.trim() && !!servings.value && servings.value > 0 && items.value.every(isComplete),
);

async function load() {
  await refreshMeals();
  if (isNew) {
    ready.value = true;
    return;
  }
  const [{ data: meal }, { data: expanded }] = await Promise.all([
    api.meals.getOne(mealId),
    api.meals.getExpanded(mealId),
  ]);
  if (!meal) {
    await router.replace("/household/meals");
    return;
  }
  name.value = meal.name;
  description.value = meal.description;
  servings.value = meal.servings;
  items.value = meal.items.map(toDraft);
  for (const entry of expanded?.recipes ?? []) {
    staleIdsByItem.value.set(entry.mealItemId, entry.staleChanges.flatMap(change => (change.id ? [change.id] : [])));
  }
  ready.value = true;
}
load();

function move(index: number, step: number) {
  const target = index + step;
  if (target < 0 || target >= items.value.length) {
    return;
  }
  const moved = items.value.splice(index, 1);
  items.value.splice(target, 0, ...moved);
}

async function save() {
  if (!canSave.value) {
    return;
  }
  const payload: MealUpdate = {
    name: name.value.trim(),
    description: description.value,
    servings: servings.value!,
    items: items.value.map(toPayload),
  };

  saving.value = true;
  // server errors, such as a meal that would contain itself, are shown by the request layer
  const { data } = isNew ? await api.meals.createOne(payload) : await api.meals.updateOne(mealId, payload);
  saving.value = false;
  if (data) {
    await router.push(`/household/meals/${data.id}`);
  }
}
</script>
