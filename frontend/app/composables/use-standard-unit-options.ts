import type { StandardizedUnitType } from "~/lib/api/types/non-generated";

export interface StandardUnitOption {
  text: string;
  value: StandardizedUnitType;
}

/** Select options for a standard unit (gram, cup, ...), shared by the units and conversions pages. */
export function useStandardUnitOptions() {
  const i18n = useI18n();

  return computed<StandardUnitOption[]>(() => [
    { text: i18n.t("data-pages.units.standard-unit-labels.fluid-ounce"), value: "fluid_ounce" },
    { text: i18n.t("data-pages.units.standard-unit-labels.cup"), value: "cup" },
    { text: i18n.t("data-pages.units.standard-unit-labels.ounce"), value: "ounce" },
    { text: i18n.t("data-pages.units.standard-unit-labels.pound"), value: "pound" },
    { text: i18n.t("data-pages.units.standard-unit-labels.milliliter"), value: "milliliter" },
    { text: i18n.t("data-pages.units.standard-unit-labels.liter"), value: "liter" },
    { text: i18n.t("data-pages.units.standard-unit-labels.gram"), value: "gram" },
    { text: i18n.t("data-pages.units.standard-unit-labels.kilogram"), value: "kilogram" },
  ]);
}
