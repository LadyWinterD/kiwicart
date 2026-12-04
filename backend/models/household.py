from pydantic import BaseModel
from typing import List, Literal, Optional

LifestyleTag = Literal["kids", "pets", "fitness", "plant-based", "zero-cook"]


class HouseholdUpdate(BaseModel):
    suburb: Optional[str] = None
    city: Optional[str] = None
    loyalty_enabled: Optional[bool] = None
    lifestyle_tags: Optional[List[LifestyleTag]] = None
    meals_per_week: Optional[int] = None
    servings: Optional[int] = None


class HouseholdOut(BaseModel):
    id: int
    suburb: str
    city: str
    loyalty_enabled: bool
    lifestyle_tags: List[str]
    meals_per_week: int
    servings: int
    radius_km: Optional[float] = 5.0  # stores within this distance of the suburb (set via /household/radius)
