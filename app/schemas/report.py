"""Read-only report rows (#157), derived from stored order snapshots on every request."""
from typing import Annotated

from pydantic import BaseModel, Field

from app.schemas.cart import PositiveId
from app.schemas.order import OrderStatus

Count = Annotated[int, Field(ge=0)]


class RestaurantRevenue(BaseModel):
    restaurant_id: PositiveId
    restaurant_name: str = Field(description=(
        "Snapshot name from the restaurant's newest order (any status) that has one, else 'Restaurant #<id>'."))
    delivered_orders: Annotated[int, Field(ge=1, description="Number of delivered orders counted.")]
    revenue: Annotated[float, Field(ge=0, description="Sum of delivered order totals, rounded to cents.")]


class MenuItemPopularity(BaseModel):
    product_id: PositiveId
    name: str = Field(description="Item name snapshot from the newest order (any status) containing it.")
    quantity: Annotated[int, Field(ge=1, description="Total quantity across non-cancelled orders.")]
    order_count: Annotated[int, Field(ge=1, description="Number of non-cancelled orders containing the item.")]


class OrderStatusCount(BaseModel):
    status: OrderStatus
    count: Count
