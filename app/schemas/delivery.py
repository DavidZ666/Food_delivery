"""Embedded delivery records and public delivery views (#150)."""
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.cart import PositiveId
from app.schemas.customer import DeliveryAddress
from app.schemas.restaurant import RequiredText
from app.schemas.timestamps import UtcTimestamp


DeliveryStatus = Literal["pending", "assigned", "picked_up", "delivered", "cancelled"]
ACTIVE_DELIVERY_STATUSES = frozenset({"pending", "assigned", "picked_up"})


class DeliveryStatusChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: DeliveryStatus
    at: UtcTimestamp


class DeliveryRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    delivery_id: PositiveId
    driver_id: PositiveId | None = None
    driver_name: RequiredText | None = None
    status: DeliveryStatus
    status_history: Annotated[list[DeliveryStatusChange], Field(min_length=1)]

    @model_validator(mode="after")
    def check_history_and_driver(self):
        if self.status_history[0].status != "pending":
            raise ValueError("Delivery history must start with pending")
        if self.status_history[-1].status != self.status:
            raise ValueError("Delivery history must end with the current status")
        times = [datetime.fromisoformat(entry.at) for entry in self.status_history]
        if any(later < earlier for earlier, later in zip(times, times[1:])):
            raise ValueError("Delivery history timestamps must not decrease")
        if self.status in {"assigned", "picked_up", "delivered"}:
            if self.driver_id is None or self.driver_name is None:
                raise ValueError("Assigned deliveries require a driver ID and name snapshot")
        return self


class Delivery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    delivery_id: int
    order_id: int
    restaurant_id: int
    restaurant_name: str | None
    delivery_address: DeliveryAddress
    driver_id: int | None
    driver_name: str | None
    status: DeliveryStatus
    status_history: list[DeliveryStatusChange]


class DeliverySummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    delivery_id: int
    status: DeliveryStatus
    driver_name: str | None


class DriverAssignment(BaseModel):
    """Body of PUT /deliveries/{delivery_id}/driver (#151)."""

    model_config = ConfigDict(extra="forbid")

    driver_id: PositiveId


class DriverRead(BaseModel):
    """Public driver listing: never the email, address, role state or password hash."""

    model_config = ConfigDict(extra="forbid")

    id: int
    name: str
    phone: str


class DeliveryStatusUpdate(BaseModel):
    """Body of POST /deliveries/{delivery_id}/status (#153); cancellation has its own route."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["picked_up", "delivered"]
