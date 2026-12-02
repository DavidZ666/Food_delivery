"""Order snapshots (#89). An order records checkout as it happened; it is never recalculated."""
import re
from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from app.schemas.cart import PositiveId, Quantity
from app.schemas.customer import DeliveryAddress
from app.schemas.restaurant import RequiredText


# Allowed moves between statuses live in app/services/order_lifecycle.py (#140).
OrderStatus = Literal["placed", "preparing", "ready_for_pickup", "out_for_delivery", "delivered", "cancelled"]
TERMINAL_ORDER_STATUSES = frozenset({"delivered", "cancelled"})
Money = Annotated[float, Field(ge=0, allow_inf_nan=False)]
_UTC_TIMESTAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,6})?Z")


def _check_utc_timestamp(value: str) -> str:
    if not _UTC_TIMESTAMP.fullmatch(value):
        raise ValueError("created_at must be a UTC ISO 8601 timestamp ending in Z")
    datetime.fromisoformat(value)  # rejects impossible dates such as month 13
    return value


UtcTimestamp = Annotated[str, AfterValidator(_check_utc_timestamp)]


def _instant(value: str) -> datetime:
    """Parse a stored timestamp for ordering; string order is wrong with fractional seconds."""
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def utc_timestamp(now: datetime | None = None) -> str:
    """Format an aware time (default: now) as the stored created_at value."""
    now = datetime.now(timezone.utc) if now is None else now
    if now.tzinfo is None:
        raise ValueError("created_at requires a timezone-aware time")
    return now.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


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
    delivery_address: DeliveryAddress
    items: Annotated[list[OrderItem], Field(min_length=1)]
    subtotal: Money
    total: Money
    status: OrderStatus
    created_at: UtcTimestamp
    status_history: list[OrderStatusChange] = Field(default_factory=list)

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
        instants = [_instant(change.at) for change in self.status_history]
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
