import { BaseCRUDAPI } from "../base/base-clients";
import { route } from "../base/route";
import type { MealCreate, MealExpanded, MealOut, MealUpdate } from "~/lib/api/types/household";

const prefix = "/api";

const routes = {
  meals: `${prefix}/households/meals`,
  mealsId: (id: string | number) => `${prefix}/households/meals/${id}`,
  mealsIdExpanded: (id: string) => `${prefix}/households/meals/${id}/expanded`,
};

export class MealAPI extends BaseCRUDAPI<MealCreate, MealOut, MealUpdate> {
  baseRoute: string = routes.meals;
  itemRoute = routes.mealsId;

  /** The meal's recipes, foods and notes scaled to `servings`; with `planEntryId`, with that day's changes. */
  async getExpanded(id: string, params: { servings?: number; planEntryId?: number } = {}) {
    // route() would write an unset parameter as the text "undefined"
    const query = Object.fromEntries(Object.entries(params).filter(([, value]) => value !== undefined));
    return await this.requests.get<MealExpanded>(route(routes.mealsIdExpanded(id), query));
  }
}
