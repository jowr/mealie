import { beforeEach, describe, expect, test, vi } from "vitest";
import { nextTick, ref } from "vue";
import type { ShoppingListOut } from "~/lib/api/types/household";
import { useShoppingListConversions } from "../use-shopping-list-conversions";
import { MOCK_ITEM, MOCK_SHOPPING_LIST } from "./mocks";
import { makeIngredientFood, makeIngredientUnit } from "~/tests/factories";

const garlic = makeIngredientFood({ id: "garlic", name: "Garlic" });
const onion = makeIngredientFood({ id: "onion", name: "Onion" });
const clove = makeIngredientUnit({ id: "clove", name: "Clove" });
const cup = makeIngredientUnit({ id: "cup", name: "Cup" });

const getMissingConversions = vi.fn();
const consolidate = vi.fn();
const createOne = vi.fn();

vi.mock("~/composables/api", () => ({
  useUserApi: () => ({
    shopping: { lists: { getMissingConversions, consolidate } },
  }),
}));

// createOne of the shared store, which also keeps the conversions page up to date
vi.mock("~/composables/store/use-food-unit-conversion-store", () => ({
  useFoodUnitConversionStore: () => ({ actions: { createOne } }),
}));

// garlic is asked in clove and cup, onion as a piece
const MISSING = [
  { food: garlic, units: [clove, cup] },
  { food: onion, units: [null] },
];

function setup() {
  const shoppingList = ref<ShoppingListOut | null>({ ...MOCK_SHOPPING_LIST, listItems: [MOCK_ITEM] });
  const refresh = vi.fn();
  const conversions = useShoppingListConversions(shoppingList, refresh);
  return { shoppingList, refresh, ...conversions };
}

describe("use-shopping-list-conversions", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    getMissingConversions.mockResolvedValue({ data: MISSING });
    consolidate.mockResolvedValue({ data: {} });
    createOne.mockResolvedValue({ id: "new" });
  });

  test("asks about every food and unit the backend lists, and nothing when the list is complete", async () => {
    const { showBanner, openConversionDialog, conversionCount, conversionQuestion } = setup();
    await vi.waitFor(() => expect(showBanner.value).toBe(true));
    expect(getMissingConversions).toHaveBeenCalledWith(MOCK_SHOPPING_LIST.id);

    openConversionDialog();
    expect(conversionCount.value).toBe(3);
    expect(conversionQuestion.value).toEqual({ food: garlic, unit: clove });

    getMissingConversions.mockResolvedValue({ data: [] });
    const empty = setup();
    await vi.waitFor(() => expect(getMissingConversions).toHaveBeenCalledTimes(2));
    await nextTick();
    expect(empty.showBanner.value).toBe(false);
  });

  test("saving posts a conversion, a null unit stays null, and the dialog moves on", async () => {
    const c = setup();
    await vi.waitFor(() => expect(c.showBanner.value).toBe(true));
    c.openConversionDialog();

    expect(c.canSaveConversion.value).toBe(false);
    c.conversionQuantity.value = 5;
    c.conversionStandardUnit.value = "gram";
    await c.saveConversion();
    expect(createOne).toHaveBeenLastCalledWith({ foodId: "garlic", unitId: "clove", standardQuantity: 5, standardUnit: "gram" });
    expect(c.conversionQuestion.value?.unit).toEqual(cup);
    expect(c.conversionQuantity.value).toBeNull();

    await c.skipConversion();
    c.conversionQuantity.value = 150;
    await c.saveConversion();
    expect(createOne).toHaveBeenLastCalledWith({ foodId: "onion", unitId: null, standardQuantity: 150, standardUnit: "gram" });
  });

  test("a double click saves the answer once", async () => {
    const c = setup();
    await vi.waitFor(() => expect(c.showBanner.value).toBe(true));
    c.openConversionDialog();
    c.conversionQuantity.value = 5;

    await Promise.all([c.saveConversion(), c.saveConversion()]);
    expect(createOne).toHaveBeenCalledTimes(1);
  });

  test("a failed save keeps the question open and is not counted as an answer", async () => {
    const c = setup();
    await vi.waitFor(() => expect(c.showBanner.value).toBe(true));
    c.openConversionDialog();
    createOne.mockResolvedValueOnce(null);

    c.conversionQuantity.value = 5;
    await c.saveConversion();
    expect(c.conversionQuestion.value?.unit).toEqual(clove);

    await c.finishConversionDialog();
    expect(consolidate).not.toHaveBeenCalled();
  });

  test("skipping posts nothing, hides that question and closes without consolidating", async () => {
    const c = setup();
    await vi.waitFor(() => expect(c.showBanner.value).toBe(true));
    c.openConversionDialog();

    await c.skipConversion();
    await c.skipConversion();
    await c.skipConversion();

    expect(createOne).not.toHaveBeenCalled();
    expect(c.conversionDialog.value).toBe(false);
    expect(consolidate).not.toHaveBeenCalled();
    expect(c.showBanner.value).toBe(false);
  });

  test("consolidates and refreshes once, only after at least one answer", async () => {
    const c = setup();
    await vi.waitFor(() => expect(c.showBanner.value).toBe(true));
    c.openConversionDialog();

    c.conversionQuantity.value = 5;
    await c.saveConversion();
    expect(consolidate).not.toHaveBeenCalled();

    // closing the dialog early, as the close button does
    await c.finishConversionDialog();
    await c.finishConversionDialog();
    expect(consolidate).toHaveBeenCalledTimes(1);
    expect(consolidate).toHaveBeenCalledWith(MOCK_SHOPPING_LIST.id);
    expect(c.refresh).toHaveBeenCalledTimes(1);
  });

  test("after an answer, questions the backend no longer reports are dropped", async () => {
    const c = setup();
    await vi.waitFor(() => expect(c.showBanner.value).toBe(true));
    c.openConversionDialog();
    expect(c.conversionCount.value).toBe(3);

    // answering garlic in clove settles garlic in cup as well
    getMissingConversions.mockResolvedValue({ data: [{ food: onion, units: [null] }] });
    c.conversionQuantity.value = 5;
    await c.saveConversion();

    expect(c.conversionCount.value).toBe(2);
    expect(c.conversionQuestion.value).toEqual({ food: onion, unit: null });
  });
});
