import { beforeEach, describe, expect, test, vi } from "vitest";
import { makeWrapper } from "~/tests/utils";
import { useMeals } from "./use-meals";

const getAll = vi.fn();
const error = vi.fn();

vi.mock("~/composables/api", () => ({ useUserApi: () => ({ meals: { getAll } }) }));
vi.mock("~/composables/use-toast", () => ({ alert: { error: (...args: unknown[]) => error(...args) } }));
vi.mock("vue-i18n", () => ({ useI18n: () => ({ t: (key: string) => key }) }));

describe("useMeals refresh", () => {
  beforeEach(() => vi.clearAllMocks());

  test("a failed load is reported and marked, so the page shows no empty state", async () => {
    getAll.mockResolvedValue({ data: null });
    const state = makeWrapper(() => useMeals());

    await state.refresh();
    expect(state.failed).toBe(true);
    expect(error).toHaveBeenCalledWith("meal.meals-load-failed");
    expect(state.meals).toEqual([]);
    expect(state.loading).toBe(false);
  });

  test("a good load clears the failure", async () => {
    getAll.mockResolvedValueOnce({ data: null }).mockResolvedValueOnce({ data: { items: [{ id: "m1", name: "Soup", items: [] }] } });
    const state = makeWrapper(() => useMeals());

    await state.refresh();
    await state.refresh();
    expect(state.failed).toBe(false);
    expect(state.meals).toHaveLength(1);
    expect(error).toHaveBeenCalledTimes(1);
  });
});
