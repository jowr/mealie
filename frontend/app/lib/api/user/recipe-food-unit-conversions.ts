import { BaseCRUDAPI } from "../base/base-clients";
import type { FoodUnitConversionCreate, FoodUnitConversionOut } from "~/lib/api/types/recipe";

const prefix = "/api";

const routes = {
  conversions: `${prefix}/food-unit-conversions`,
  conversionsId: (id: string) => `${prefix}/food-unit-conversions/${id}`,
};

export class FoodUnitConversionAPI extends BaseCRUDAPI<FoodUnitConversionCreate, FoodUnitConversionOut> {
  baseRoute: string = routes.conversions;
  itemRoute = routes.conversionsId;
}
