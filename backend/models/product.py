from pydantic import BaseModel
from typing import List, Optional


class CartAddRequest(BaseModel):
    product_id: Optional[int] = None
    recipe_id: Optional[int] = None
    store_id: Optional[int] = None
    quantity: int = 1
