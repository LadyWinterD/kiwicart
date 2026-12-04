from pydantic import BaseModel
from typing import List, Optional


class CartAddRequest(BaseModel):
    product_id: Optional[int] = None
    recipe_id: Optional[int] = None
    store_id: Optional[int] = None
    quantity: int = 1
    # what the line is ('milk'), so the cart can move it to another store
    item_key: Optional[str] = None
