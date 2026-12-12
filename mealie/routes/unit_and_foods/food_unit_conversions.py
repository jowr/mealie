from functools import cached_property

from fastapi import APIRouter, Depends, HTTPException
from pydantic import UUID4

from mealie.routes._base.base_controllers import BaseUserController
from mealie.routes._base.controller import controller
from mealie.routes._base.mixins import HttpRepo
from mealie.routes._base.permissions import Perm, not_found, require
from mealie.routes._base.routers import MealieCrudRoute
from mealie.schema import mapper
from mealie.schema.recipe.recipe_food_unit_conversion import (
    FoodUnitConversionCreate,
    FoodUnitConversionOut,
    FoodUnitConversionPagination,
    FoodUnitConversionSave,
)
from mealie.schema.response.pagination import PaginationQuery

router = APIRouter(
    prefix="/food-unit-conversions", tags=["Recipes: Food Unit Conversions"], route_class=MealieCrudRoute
)


@controller(router)
class FoodUnitConversionsController(BaseUserController):
    @cached_property
    def repo(self):
        return self.repos.food_unit_conversions

    @cached_property
    def mixins(self):
        return HttpRepo[FoodUnitConversionSave, FoodUnitConversionOut, FoodUnitConversionCreate](
            self.repo,
            self.logger,
            self.registered_exceptions,
        )

    def _validate_conversion(self, data: FoodUnitConversionCreate, item_id: UUID4 | None = None) -> None:
        """Answer 404 unless the food and unit belong to the group, and 409 on a second piece conversion."""
        if not self.repos.ingredient_foods.get_one(data.food_id):
            raise not_found("Food not found.")
        if data.unit_id is not None and not self.repos.ingredient_units.get_one(data.unit_id):
            raise not_found("Unit not found.")

        if data.unit_id is not None:
            return

        # the unique constraint ignores NULL unit_id, so a second piece conversion is checked here
        query = PaginationQuery(page=1, per_page=-1, query_filter=f"food_id={data.food_id}")
        for conversion in self.repo.page_all(query).items:
            if conversion.unit_id is None and conversion.id != item_id:
                raise HTTPException(status_code=409, detail="This food already has a conversion without a unit.")

    @router.get("", response_model=FoodUnitConversionPagination)
    def get_all(self, q: PaginationQuery = Depends(PaginationQuery)):
        response = self.repo.page_all(pagination=q, override=FoodUnitConversionOut)
        response.set_pagination_guides(router.url_path_for("get_all"), q.model_dump())
        return response

    @router.post("", response_model=FoodUnitConversionOut, status_code=201, dependencies=[require(Perm.GROUP_ORGANIZE)])
    def create_one(self, data: FoodUnitConversionCreate):
        self._validate_conversion(data)
        save_data = mapper.cast(data, FoodUnitConversionSave, group_id=self.group_id)
        return self.mixins.create_one(save_data)

    @router.get("/{item_id}", response_model=FoodUnitConversionOut)
    def get_one(self, item_id: UUID4):
        return self.mixins.get_one(item_id)

    @router.put("/{item_id}", response_model=FoodUnitConversionOut, dependencies=[require(Perm.GROUP_ORGANIZE)])
    def update_one(self, item_id: UUID4, data: FoodUnitConversionCreate):
        self._validate_conversion(data, item_id)
        return self.mixins.update_one(data, item_id)

    @router.delete("/{item_id}", response_model=FoodUnitConversionOut, dependencies=[require(Perm.GROUP_ORGANIZE)])
    def delete_one(self, item_id: UUID4):
        return self.mixins.delete_one(item_id)  # type: ignore
