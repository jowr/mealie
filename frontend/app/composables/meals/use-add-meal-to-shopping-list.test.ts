import { beforeEach, describe, expect, test, vi } from "vitest";
import { addMealsToList, useAddMealToShoppingList } from "./use-add-meal-to-shopping-list";
import { makeShoppingList } from "~/tests/factories";

const getAll = vi.fn();
const addMeal = vi.fn();
const push = vi.fn();
const alertSuccess = vi.hoisted(() => vi.fn());

vi.mock("~/composables/api", () => ({
  useUserApi: () => ({ shopping: { lists: { getAll, addMeal } } }),
}));
vi.mock("~/composables/use-toast", () => ({ alert: { success: alertSuccess } }));
vi.mock("vue-i18n", async importOriginal => ({
  ...(await importOriginal<typeof import("vue-i18n")>()),
  useI18n: () => ({ t: (key: string) => key }),
}));
vi.stubGlobal("useRouter", () => ({ push }));

const list = makeShoppingList({ id: "list-1", name: "Weekly" });

beforeEach(() => {
  getAll.mockReset();
  addMeal.mockReset();
  push.mockReset();
  alertSuccess.mockReset();
  getAll.mockResolvedValue({ data: { items: [list] } });
});

describe("useAddMealToShoppingList", () => {
  test("loads the lists and opens the picker", async () => {
    const { pickList, pickerOpen, shoppingLists } = useAddMealToShoppingList();
    await pickList({ mealId: "meal-1", servings: 6 });
    expect(pickerOpen.value).toBe(true);
    expect(shoppingLists.value).toEqual([list]);
  });

  test("posts the chosen servings and plan entry, then closes the picker", async () => {
    addMeal.mockResolvedValue({ data: { id: "list-1" } });
    const { pickList, addToList, pickerOpen } = useAddMealToShoppingList();
    await pickList({ mealId: "meal-1", servings: 6, planEntryId: 12 });

    expect(await addToList(list)).toBe(true);

    expect(addMeal).toHaveBeenCalledWith("list-1", { mealId: "meal-1", servings: 6, planEntryId: 12 });
    expect(pickerOpen.value).toBe(false);
    expect(alertSuccess).toHaveBeenCalledOnce();
  });

  test("shows no success notice when the request failed", async () => {
    addMeal.mockResolvedValue({ data: null, error: new Error("nope") });
    const { pickList, addToList } = useAddMealToShoppingList();
    await pickList({ mealId: "meal-1", servings: 2 });

    expect(await addToList(list)).toBe(false);

    expect(alertSuccess).not.toHaveBeenCalled();
  });

  test("does nothing before a meal was picked", async () => {
    const { addToList } = useAddMealToShoppingList();
    await addToList(list);
    expect(addMeal).not.toHaveBeenCalled();
  });
});

describe("addMealsToList", () => {
  test("sends one request per meal, in order, with its own plan entry", async () => {
    addMeal.mockResolvedValue({ data: { id: "list-1" } });
    const api = { shopping: { lists: { addMeal } } } as unknown as Parameters<typeof addMealsToList>[0];

    const count = await addMealsToList(api, "list-1", [
      { mealId: "meal-1", servings: 4, planEntryId: 1 },
      { mealId: "meal-1", servings: 6, planEntryId: 2 },
    ]);

    expect(count).toBe(2);
    expect(addMeal.mock.calls).toEqual([
      ["list-1", { mealId: "meal-1", servings: 4, planEntryId: 1 }],
      ["list-1", { mealId: "meal-1", servings: 6, planEntryId: 2 }],
    ]);
  });

  test("counts only the meals that were added", async () => {
    addMeal.mockResolvedValueOnce({ data: { id: "list-1" } }).mockResolvedValueOnce({ data: null });
    const api = { shopping: { lists: { addMeal } } } as unknown as Parameters<typeof addMealsToList>[0];

    expect(await addMealsToList(api, "list-1", [
      { mealId: "a", servings: 1, planEntryId: 1 },
      { mealId: "b", servings: 1, planEntryId: 2 },
    ])).toBe(1);
  });
});
