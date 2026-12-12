from typing import Literal

from pydantic import UUID4
from sqlalchemy import String, cast, select
from sqlalchemy.orm import Session

from mealie.db.models.household.shopping_list import ShoppingList, ShoppingListMealReference


class NotSet:
    def __bool__(self):
        return False


NOT_SET = NotSet()


def repoint_meal_contributions(
    session: Session, group_id: UUID4 | None, field: Literal["food_id", "unit_id"], from_id: UUID4, to_id: UUID4
) -> None:
    """Replace a merged-away food or unit id in the stored contributions of the group's meal references."""
    # the contributions are JSON, so the rows that mention the id are found by text and then rewritten
    refs = session.scalars(
        select(ShoppingListMealReference)
        .join(ShoppingList)
        .where(
            ShoppingList.group_id == group_id,
            cast(ShoppingListMealReference.contributions, String).contains(str(from_id)),
        )
    ).all()
    for ref in refs:
        items = [
            {**item, field: str(to_id)} if item.get(field) == str(from_id) else item
            for item in ref.contributions["items"]
        ]
        ref.contributions = {**ref.contributions, "items": items}  # a new dict, so the change is detected
