<template>
  <div>
    <!-- Seed Dialog -->
    <BaseDialog
      v-model="seedDialog"
      bottom-sheet
      :icon="$globals.icons.database"
      :title="$t('data-pages.seed-data')"
      can-confirm
      @confirm="seedDatabase"
    >
      <v-card-text>
        <div class="pb-2">
          {{ $t("data-pages.food-unit-conversions.seed-dialog-text") }}
        </div>
        <v-autocomplete
          v-model="locale"
          :items="locales"
          item-title="name"
          :custom-filter="normalizeFilter"
          :label="$t('data-pages.select-language')"
          class="my-3"
          hide-details
          variant="outlined"
          offset
        >
          <template #item="{ item, props }">
            <v-list-item v-bind="props">
              <v-list-item-subtitle>
                {{ item.raw.progress }}% {{ $t("language-dialog.translated") }}
              </v-list-item-subtitle>
            </v-list-item>
          </template>
        </v-autocomplete>
      </v-card-text>
    </BaseDialog>

    <GroupDataPage
      :icon="$globals.icons.units"
      :title="$t('data-pages.food-unit-conversions.title')"
      :create-title="$t('data-pages.food-unit-conversions.create')"
      :edit-title="$t('data-pages.food-unit-conversions.edit')"
      :table-headers="tableHeaders"
      :table-config="tableConfig"
      :data="rows"
      initial-sort="foodName"
      :bulk-actions="[{ icon: $globals.icons.delete, text: $t('general.delete'), event: 'delete-selected' }]"
      :create-form="createForm"
      :edit-form="editForm"
      @create-one="handleCreate"
      @edit-one="handleEdit"
      @delete-one="actions.deleteOne"
      @bulk-action="handleBulkAction"
    >
      <template #table-button-bottom>
        <BaseButton :icon="$globals.icons.database" @click="seedDialog = true">
          {{ $t("data-pages.seed") }}
        </BaseButton>
      </template>
    </GroupDataPage>
  </div>
</template>

<script setup lang="ts">
import type { LocaleObject } from "@nuxtjs/i18n";
import { validators } from "~/composables/use-validators";
import { useUserApi } from "~/composables/api";
import type { FoodUnitConversionCreate, FoodUnitConversionOut } from "~/lib/api/types/recipe";
import { useLocales } from "~/composables/use-locales";
import { normalizeFilter } from "~/composables/use-utils";
import { useStandardUnitOptions } from "~/composables/use-standard-unit-options";
import { useFoodStore, useFoodUnitConversionStore, useUnitStore } from "~/composables/store";
import type { AutoFormItems } from "~/types/auto-forms";
import type { TableHeaders, TableConfig } from "~/components/global/CrudTable.vue";
import { fieldTypes } from "~/composables/forms";

const userApi = useUserApi();
const i18n = useI18n();

const tableConfig: TableConfig = {
  hideColumns: true,
  canExport: true,
};
const tableHeaders: TableHeaders[] = [
  {
    text: i18n.t("shopping-list.food"),
    value: "foodName",
    show: true,
    sortable: true,
  },
  {
    text: i18n.t("recipe.unit"),
    value: "unitName",
    show: true,
    sortable: true,
  },
  {
    text: i18n.t("recipe.quantity"),
    value: "standardQuantity",
    show: true,
    sortable: true,
  },
  {
    text: i18n.t("data-pages.units.standard-unit"),
    value: "standardUnitLabel",
    show: true,
    sortable: true,
  },
];

const { store: conversions, actions } = useFoodUnitConversionStore();
const { store: foods } = useFoodStore();
const { store: units } = useUnitStore();
const standardUnitOptions = useStandardUnitOptions();

// Rows carry the readable names; `name` is what the delete dialogs show ("garlic / clove").
const rows = computed(() => {
  const foodNames = new Map(foods.value.map(food => [food.id, food.name]));
  const unitNames = new Map(units.value.map(unit => [unit.id, unit.name]));
  const standardUnitLabels = new Map(standardUnitOptions.value.map(option => [option.value, option.text]));

  return conversions.value.map((conversion) => {
    const foodName = foodNames.get(conversion.foodId) ?? "";
    const unitName = conversion.unitId
      ? (unitNames.get(conversion.unitId) ?? "")
      : i18n.t("data-pages.food-unit-conversions.piece");

    return {
      ...conversion,
      foodName,
      unitName,
      standardUnitLabel: standardUnitLabels.get(conversion.standardUnit) ?? conversion.standardUnit,
      name: `${foodName} / ${unitName}`,
    };
  });
});

// ============================================================
// Form items (shared)
const formItems = computed<AutoFormItems>(() => [
  {
    label: i18n.t("shopping-list.food"),
    varName: "foodId",
    type: fieldTypes.AUTOCOMPLETE,
    options: foods.value.map(food => ({ text: food.name, value: food.id })),
    selectReturnValue: "value",
    rules: [validators.required],
  },
  {
    label: i18n.t("recipe.unit"),
    varName: "unitId",
    type: fieldTypes.AUTOCOMPLETE,
    options: units.value.map(unit => ({ text: unit.name, value: unit.id })),
    selectReturnValue: "value",
    clearable: true,
    hint: i18n.t("data-pages.food-unit-conversions.unit-hint"),
  },
  {
    cols: 5,
    label: i18n.t("recipe.quantity"),
    varName: "standardQuantity",
    type: fieldTypes.NUMBER,
    numberInputConfig: {
      min: 0,
      max: undefined,
      precision: null,
      controlVariant: "hidden",
    },
    // required also rejects 0, which the backend does not accept
    rules: [validators.required],
  },
  {
    cols: 7,
    label: i18n.t("data-pages.units.standard-unit"),
    varName: "standardUnit",
    type: fieldTypes.SELECT,
    selectReturnValue: "value",
    options: standardUnitOptions.value,
    rules: [validators.required],
  },
]);

// ============================================================
// Create
function emptyConversion() {
  return { foodId: "", unitId: null, standardQuantity: undefined, standardUnit: "gram" } as unknown as FoodUnitConversionCreate;
}

const createForm = reactive({
  items: formItems,
  data: emptyConversion(),
});

async function handleCreate(createFormData: FoodUnitConversionCreate) {
  // @ts-expect-error createOne expects an id, which does not exist yet
  await actions.createOne(createFormData);
  createForm.data = emptyConversion();
}

// ============================================================
// Edit
const editForm = reactive({
  items: formItems,
  data: {} as FoodUnitConversionOut,
});

async function handleEdit(editFormData: FoodUnitConversionOut) {
  await actions.updateOne(editFormData);
  editForm.data = {} as FoodUnitConversionOut;
}

// ============================================================
// Bulk Actions
async function handleBulkAction(event: string, items: FoodUnitConversionOut[]) {
  if (event === "delete-selected") {
    await actions.deleteMany(items.map(item => item.id));
  }
}

// ============================================================
// Seed
const seedDialog = ref(false);
const locale = ref("");

const { locales: LOCALES, locale: currentLocale } = useLocales();

onMounted(() => {
  locale.value = currentLocale.value;
});

const locales = LOCALES.filter(locale =>
  (i18n.locales.value as LocaleObject[]).map(i18nLocale => i18nLocale.code).includes(locale.value as any),
);

async function seedDatabase() {
  const { data } = await userApi.seeders.foodUnitConversions({ locale: locale.value });

  if (data) {
    actions.refresh();
  }
}
</script>
