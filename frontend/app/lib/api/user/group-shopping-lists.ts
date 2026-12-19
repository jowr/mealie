import { BaseCRUDAPI } from "../base/base-clients";
import type { ApiRequestInstance } from "~/lib/api/types/non-generated";
import type {
  ShoppingListAddMealParams,
  ShoppingListAddRecipeParamsBulk,
  ShoppingListCreate,
  ShoppingListItemCreate,
  ShoppingListItemOut,
  ShoppingListItemUpdateBulk,
  ShoppingListMissingConversionOut,
  ShoppingListMultiPurposeLabelUpdate,
  ShoppingListOut,
  ShoppingListUpdate,
} from "~/lib/api/types/household";

const prefix = "/api";

const routes = {
  shoppingLists: `${prefix}/households/shopping/lists`,
  shoppingListsId: (id: string) => `${prefix}/households/shopping/lists/${id}`,
  shoppingListIdAddRecipe: (id: string) => `${prefix}/households/shopping/lists/${id}/recipe`,
  shoppingListIdRemoveRecipe: (id: string, recipeId: string) => `${prefix}/households/shopping/lists/${id}/recipe/${recipeId}/delete`,
  shoppingListIdAddMeal: (id: string) => `${prefix}/households/shopping/lists/${id}/meal`,
  shoppingListIdRemoveMeal: (id: string, referenceId: string) => `${prefix}/households/shopping/lists/${id}/meal/${referenceId}/delete`,
  shoppingListIdMissingConversions: (id: string) => `${prefix}/households/shopping/lists/${id}/missing-conversions`,
  shoppingListIdConsolidate: (id: string) => `${prefix}/households/shopping/lists/${id}/consolidate`,
  shoppingListIdUpdateLabelSettings: (id: string) => `${prefix}/households/shopping/lists/${id}/label-settings`,

  shoppingListItems: `${prefix}/households/shopping/items`,
  shoppingListItemsCreateBulk: `${prefix}/households/shopping/items/create-bulk`,
  shoppingListItemsId: (id: string) => `${prefix}/households/shopping/items/${id}`,
};

export class ShoppingListsApi extends BaseCRUDAPI<ShoppingListCreate, ShoppingListOut, ShoppingListUpdate> {
  baseRoute = routes.shoppingLists;
  itemRoute = routes.shoppingListsId;

  async addRecipes(itemId: string, data: ShoppingListAddRecipeParamsBulk[]) {
    return await this.requests.post(routes.shoppingListIdAddRecipe(itemId), data);
  }

  async removeRecipe(itemId: string, recipeId: string, recipeDecrementQuantity = 1) {
    return await this.requests.post(routes.shoppingListIdRemoveRecipe(itemId, recipeId), { recipeDecrementQuantity });
  }

  async addMeal(itemId: string, data: ShoppingListAddMealParams) {
    return await this.requests.post<ShoppingListOut>(routes.shoppingListIdAddMeal(itemId), data);
  }

  async removeMeal(itemId: string, referenceId: string) {
    return await this.requests.post<ShoppingListOut>(routes.shoppingListIdRemoveMeal(itemId, referenceId), {});
  }

  async getMissingConversions(itemId: string) {
    return await this.requests.get<ShoppingListMissingConversionOut[]>(routes.shoppingListIdMissingConversions(itemId));
  }

  async consolidate(itemId: string) {
    return await this.requests.post<ShoppingListOut>(routes.shoppingListIdConsolidate(itemId), {});
  }

  async updateLabelSettings(itemId: string, listSettings: ShoppingListMultiPurposeLabelUpdate[]) {
    return await this.requests.put(routes.shoppingListIdUpdateLabelSettings(itemId), listSettings);
  }
}

export class ShoppingListItemsApi extends BaseCRUDAPI<
  ShoppingListItemCreate,
  ShoppingListItemOut,
  ShoppingListItemUpdateBulk
> {
  baseRoute = routes.shoppingListItems;
  itemRoute = routes.shoppingListItemsId;

  async createMany(items: ShoppingListItemCreate[]) {
    return await this.requests.post(routes.shoppingListItemsCreateBulk, items);
  }

  async updateMany(items: ShoppingListItemOut[]) {
    return await this.requests.put(routes.shoppingListItems, items);
  }

  async deleteMany(items: ShoppingListItemOut[]) {
    let query = "?";

    items.forEach((item) => {
      query += `ids=${item.id}&`;
    });

    return await this.requests.delete(routes.shoppingListItems + query);
  }
}

export class ShoppingApi {
  public lists: ShoppingListsApi;
  public items: ShoppingListItemsApi;

  constructor(requests: ApiRequestInstance) {
    this.lists = new ShoppingListsApi(requests);
    this.items = new ShoppingListItemsApi(requests);
  }
}
