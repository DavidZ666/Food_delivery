"""Shared public order conversion for checkout, lifecycle and order reads."""
from app.schemas.delivery import DeliverySummary
from app.schemas.order import Order, OrderRecord


def to_public_order(record: dict) -> Order:
    stored = OrderRecord.model_validate(record, strict=True)
    latest = max(stored.deliveries, key=lambda delivery: delivery.delivery_id, default=None)
    fields = stored.model_dump(exclude={"cart_consumption", "deliveries", "delivery"})
    fields["delivery"] = None if latest is None else DeliverySummary(
        delivery_id=latest.delivery_id, status=latest.status, driver_name=latest.driver_name,
    )
    return Order.model_validate(fields, strict=True)
