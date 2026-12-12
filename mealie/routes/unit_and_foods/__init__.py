from fastapi import APIRouter

from . import food_unit_conversions, foods, units

router = APIRouter()

router.include_router(food_unit_conversions.router)
router.include_router(foods.router)
router.include_router(units.router)
