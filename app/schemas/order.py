"""Order snapshots (#89). An order records checkout as it happened; it is never recalculated."""
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.cart import PositiveId, Quantity
from app.schemas.customer import DeliveryAddress
from app.schemas.restaurant import RequiredText
from app.schemas.delivery import DeliveryRecord, DeliverySummary
from app.schemas.timestamps import UtcTimestamp, utc_timestamp


# Allowed moves between statuses live in app/services/order_lifecycle.py (#140).
OrderStatus = Literal["placed", "preparing", "ready_for_pickup", "out_for_delivery", "delivered", "cancelled"]
TERMINAL_ORDER_STATUSES = frozenset({"delivered", "cancelled"})
Money = Annotated[float, Field(ge=0, allow_inf_nan=False)]


class OrderItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: PositiveId
    name: RequiredText
    unit_price: Annotated[float, Field(gt=0, allow_inf_nan=False)]
    quantity: Quantity
    line_total: Money

    @model_validator(mode="after")
    def check_line_total(self):
        if self.line_total != round(self.unit_price * self.quantity, 2):
            raise ValueError("line_total must equal unit_price x quantity, rounded to cents")
        return self


class OrderStatusChange(BaseModel):
    """One entry of an order's status history: the status entered and when."""

    model_config = ConfigDict(extra="forbid")

    status: OrderStatus
    at: UtcTimestamp


class OrderStatusUpdate(BaseModel):
    """Management may only start preparation or mark an order ready for pickup."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["preparing", "ready_for_pickup"]


class Order(BaseModel):
    """Stored and returned order. Totals are stored, unlike a cart's derived totals."""

    model_config = ConfigDict(extra="forbid")

    order_id: PositiveId
    customer_id: PositiveId
    restaurant_id: PositiveId
    restaurant_name: RequiredText | None = Field(
        default=None,
        description="Restaurant name copied at checkout; null for legacy orders without this snapshot.",
    )
    delivery_address: DeliveryAddress
    items: Annotated[list[OrderItem], Field(min_length=1)]
    subtotal: Money
    total: Money
    status: OrderStatus
    created_at: UtcTimestamp
    status_history: list[OrderStatusChange] = Field(default_factory=list)
    delivery: DeliverySummary | None = Field(default=None, description="Latest delivery summary, derived from stored deliveries; null when absent.")

    @model_validator(mode="after")
    def check_items_totals_and_history(self):
        product_ids = [item.product_id for item in self.items]
        if len(set(product_ids)) != len(product_ids):
            raise ValueError("Order items must have unique product IDs")
        if self.subtotal != round(sum(item.line_total for item in self.items), 2):
            raise ValueError("subtotal must equal the sum of line totals")
        if self.total != self.subtotal:
            # No tax, fees or delivery charge in M2.
            raise ValueError("total must equal subtotal")
        self._check_status_history()
        return self

    def _check_status_history(self) -> None:
        if not self.status_history:
            # Records saved before M3 have no history; only a placed order can be one.
            if self.status != "placed":
                raise ValueError("status_history is required once an order leaves placed")
            self.status_history = [OrderStatusChange(status="placed", at=self.created_at)]
            return
        first, last = self.status_history[0], self.status_history[-1]
        if first.status != "placed" or first.at != self.created_at:
            raise ValueError("status_history must start with placed at created_at")
        if last.status != self.status:
            raise ValueError("The last status_history entry must match status")
        instants = [datetime.fromisoformat(change.at) for change in self.status_history]
        if any(later < earlier for earlier, later in zip(instants, instants[1:])):
            raise ValueError("status_history timestamps must not decrease")


class CartConsumption(BaseModel):
    """Internal receipt: this cart generation was purchased with the order."""

    model_config = ConfigDict(extra="forbid")

    cart_id: PositiveId
    generation: Annotated[int, Field(ge=0, strict=True)]


class OrderRecord(Order):
    """Stored order; extra metadata on existing records is preserved, not rejected."""

    model_config = ConfigDict(extra="ignore")

    cart_consumption: CartConsumption | None = None
    deliveries: list[DeliveryRecord] = Field(default_factory=list)
