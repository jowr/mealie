<template>
  <v-container class="narrow-container">
    <BaseDialog
      v-model="deleteDialog"
      bottom-sheet
      :title="$t('general.delete-with-name', { name: $t('meal.meal') })"
      :icon="$globals.icons.alertCircle"
      color="error"
      can-confirm
      @confirm="confirmDelete"
    >
      <v-card-text>
        <p>{{ $t("general.confirm-delete-generic-with-name", { name: $t("meal.meal") }) }}</p>
        <p
          v-if="deleteTarget"
          class="mt-4 ml-4"
        >
          {{ deleteTarget.name }}
        </p>
      </v-card-text>
    </BaseDialog>

    <BasePageTitle divider>
      <template #title>
        {{ $t("meal.meals") }}
      </template>
      {{ $t("meal.meals-description") }}
    </BasePageTitle>

    <div
      v-if="meals.length"
      class="d-flex ga-3 mb-4"
    >
      <v-text-field
        v-model="search"
        :placeholder="$t('meal.search-meals')"
        :prepend-inner-icon="$globals.icons.search"
        variant="outlined"
        density="compact"
        clearable
        hide-details
      />
      <BaseButton
        create
        to="/household/meals/new/edit"
      />
    </div>

    <v-card
      v-if="!loading && !failed && !meals.length"
      variant="outlined"
      class="text-center pa-6"
    >
      <p class="mb-4">
        {{ $t("meal.no-meals") }}
      </p>
      <BaseButton
        create
        to="/household/meals/new/edit"
      />
    </v-card>

    <p
      v-else-if="meals.length && !filtered.length"
      class="text-medium-emphasis"
    >
      {{ $t("search.no-results") }}
    </p>

    <v-card
      v-for="meal in filtered"
      :key="meal.id"
      variant="outlined"
      class="mb-3"
      :data-testid="`meal-card-${meal.name}`"
    >
      <v-card-title>
        <NuxtLink
          :to="`/household/meals/${meal.id}`"
          class="text-primary text-decoration-none"
        >
          {{ meal.name }}
        </NuxtLink>
      </v-card-title>
      <v-card-subtitle>
        {{ $t("meal.servings-count", { count: meal.servings }) }}
        &middot;
        {{ $t("meal.items-count", meal.items.length) }}
      </v-card-subtitle>
      <v-card-text v-if="recipeNames(meal).length">
        {{ recipeNames(meal).join(", ") }}
      </v-card-text>
      <v-card-actions>
        <v-btn
          variant="text"
          :to="`/household/meals/${meal.id}`"
          :prepend-icon="$globals.icons.chefHat"
        >
          {{ $t("meal.open") }}
        </v-btn>
        <v-btn
          variant="text"
          :to="`/household/meals/${meal.id}/edit`"
          :prepend-icon="$globals.icons.edit"
        >
          {{ $t("general.edit") }}
        </v-btn>
        <v-spacer />
        <v-btn
          variant="text"
          color="error"
          :prepend-icon="$globals.icons.delete"
          @click="askDelete(meal)"
        >
          {{ $t("general.delete") }}
        </v-btn>
      </v-card-actions>
    </v-card>
  </v-container>
</template>

<script setup lang="ts">
import { recipeNames, useMeals } from "~/composables/use-meals";
import type { MealOut } from "~/lib/api/types/household";

definePageMeta({
  middleware: ["auth"],
});

const i18n = useI18n();
useSeoMeta({
  title: i18n.t("meal.meals"),
});

const { meals, filtered, search, loading, failed, refresh, deleteMeal } = useMeals();
refresh();

const deleteDialog = ref(false);
const deleteTarget = ref<MealOut | null>(null);

function askDelete(meal: MealOut) {
  deleteTarget.value = meal;
  deleteDialog.value = true;
}

async function confirmDelete() {
  if (deleteTarget.value) {
    await deleteMeal(deleteTarget.value);
  }
}
</script>
