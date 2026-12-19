from functools import cached_property

from fastapi import APIRouter, Depends, Query
from pydantic import UUID4

from mealie.routes._base.base_controllers import BaseUserController
from mealie.routes._base.controller import controller
from mealie.routes._base.mixins import HttpRepo
from mealie.routes._base.permissions import bad_request
from mealie.schema.household.meal import (
    MealCreate,
    MealExpanded,
    MealOut,
    MealPagination,
    MealSave,
    MealUpdate,
)
from mealie.schema.response.pagination import PaginationQuery
from mealie.services.household_services.meal_service import MealExpansionError, MealService

router = APIRouter(prefix="/households/meals", tags=["Households: Meals"])


@controller(router)
class MealController(BaseUserController):
    @cached_property
    def repo(self):
        return self.repos.household_meals

    @cached_property
    def service(self) -> MealService:
        return MealService(self.repos)

    @property
    def mixins(self):
        return HttpRepo[MealSave, MealOut, MealUpdate](self.repo, self.logger)

    @router.get("", response_model=MealPagination)
    def get_all(self, q: PaginationQuery = Depends(PaginationQuery), search: str | None = None):
        response = self.repo.page_all(pagination=q, search=search)
        response.set_pagination_guides(router.url_path_for("get_all"), q.model_dump())
        return response

    @router.post("", response_model=MealOut, status_code=201)
    def create_one(self, data: MealCreate):
        try:
            self.service.validate(data, None)
        except MealExpansionError as e:
            raise bad_request(str(e)) from e
        save = data.cast(MealSave, group_id=self.group_id, household_id=self.household_id)
        return self.mixins.create_one(save)

    @router.get("/{item_id}", response_model=MealOut)
    def get_one(self, item_id: UUID4):
        return self.mixins.get_one(item_id)

    @router.put("/{item_id}", response_model=MealOut)
    def update_one(self, item_id: UUID4, data: MealUpdate):
        self.mixins.get_one(item_id)  # 404 before anything is looked up in the body
        try:
            self.service.validate(data, item_id)
        except MealExpansionError as e:
            raise bad_request(str(e)) from e
        return self.mixins.update_one(data, item_id)

    @router.delete("/{item_id}", response_model=MealOut)
    def delete_one(self, item_id: UUID4):
        return self.mixins.delete_one(item_id)

    @router.get("/{item_id}/expanded", response_model=MealExpanded)
    def get_expanded(
        self,
        item_id: UUID4,
        servings: float | None = Query(None, gt=0),
        plan_entry_id: int | None = Query(None, alias="planEntryId"),
    ):
        """Expand a meal; with `plan_entry_id`, use that day's servings and changes."""
        try:
            return self.service.expand_plan_entry(item_id, servings, plan_entry_id)
        except MealExpansionError as e:
            raise bad_request(str(e)) from e
