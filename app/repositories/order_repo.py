import copy
from typing import Callable

from pydantic import TypeAdapter

from app.core.config import get_data_dir
from app.core.errors import NotFoundError
from app.repositories.json_store import read_json_array, update_json
from app.schemas.order import CartConsumption, Order, OrderRecord
from app.schemas.delivery import ACTIVE_DELIVERY_STATUSES
from app.schemas.timestamps import utc_timestamp


class OrderRecordNotFoundError(NotFoundError):
    pass


class DeliveryRecordNotFoundError(NotFoundError):
    pass


# Checkout's snapshot; a stored order may change its status and history, never these.
SNAPSHOT_FIELDS = ("order_id", "customer_id", "restaurant_id", "restaurant_name", "delivery_address",
                   "items", "subtotal", "total", "created_at", "cart_consumption")
_MISSING = object()


def _path():
    return get_data_dir() / "orders.json"


def _validate_records(records) -> None:
    """Reject malformed storage before reads or writes rely on it."""
    validated = TypeAdapter(list[OrderRecord]).validate_python(records, strict=True)
    order_ids = [order.order_id for order in validated]
    if len(set(order_ids)) != len(order_ids):
        raise ValueError("Stored order IDs must be unique")
    receipts = [(order.customer_id, order.cart_consumption.cart_id, order.cart_consumption.generation)
                for order in validated if order.cart_consumption is not None]
    if len(set(receipts)) != len(receipts):
        raise ValueError("A cart generation may only be consumed once")
    if any("delivery" in record for record in records):
        raise ValueError("The public delivery summary must not be stored")
    delivery_ids = [delivery.delivery_id for order in validated for delivery in order.deliveries]
    if len(set(delivery_ids)) != len(delivery_ids):
        raise ValueError("Stored delivery IDs must be globally unique")
    for order in validated:
        active = [delivery for delivery in order.deliveries if delivery.status in ACTIVE_DELIVERY_STATUSES]
        if len(active) > 1:
            raise ValueError("An order may have at most one active delivery")
        for delivery in active:
            required = "out_for_delivery" if delivery.status == "picked_up" else "ready_for_pickup"
            if order.status != required:
                raise ValueError("Active delivery and order statuses are inconsistent")
        if order.status == "out_for_delivery" and sum(d.status == "picked_up" for d in active) != 1:
            raise ValueError("An out_for_delivery order requires exactly one picked_up delivery")
        if order.status == "delivered":
            latest = max(order.deliveries, key=lambda d: d.delivery_id, default=None)
            if latest is None or latest.status != "delivered":
                raise ValueError("A delivered order requires its latest delivery to be delivered")
        elif any(delivery.status == "delivered" for delivery in order.deliveries):
            raise ValueError("A delivered delivery requires its order to be delivered")


def _check_snapshot(old: dict, new: dict) -> None:
    if any(old.get(field, _MISSING) != new.get(field, _MISSING) for field in SNAPSHOT_FIELDS):
        raise ValueError("Order snapshot fields are immutable")


def _check_delivery_history(old: dict, new: dict) -> None:
    """Deliveries are append-only; a dropped or renumbered ID could be allocated again."""
    kept = {delivery["delivery_id"] for delivery in new.get("deliveries", [])}
    if any(delivery["delivery_id"] not in kept for delivery in old.get("deliveries", [])):
        raise ValueError("Stored deliveries cannot be removed or renumbered")


def _records() -> list[dict]:
    records = read_json_array(_path())
    _validate_records(records)
    return records


def _public(record: dict) -> dict:
    return {key: value for key, value in record.items() if key != "cart_consumption"}


def list_all() -> list[dict]:
    return [_public(record) for record in _records()]


def consumed_cart_generations() -> set[tuple[int, int, int]]:
    """Read receipts without requiring an orders file in legacy cart-only stores."""
    try:
        records = _records()
    except FileNotFoundError:
        return set()
    return {(record["customer_id"], receipt["cart_id"], receipt["generation"])
            for record in records if (receipt := record.get("cart_consumption")) is not None}


def get_by_id(order_id: int) -> dict | None:
    return next((r for r in list_all() if r["order_id"] == order_id), None)


def list_by_customer(customer_id: int) -> list[dict]:
    """The customer's orders in storage (creation) order."""
    return [r for r in list_all() if r["customer_id"] == customer_id]


def create(fields: dict) -> dict:
    """Validate a snapshot, allocate the next order ID and append in one transaction.

    Orders are append-only; IDs are never reused.
    """
    if "order_id" in fields:
        raise ValueError("order_id is assigned by the repository")
    fields = dict(fields)
    receipt = fields.pop("cart_consumption", None)
    if receipt is not None:
        receipt = CartConsumption.model_validate(receipt, strict=True).model_dump()

    def append(records):
        _validate_records(records)
        order_id = max((record["order_id"] for record in records), default=0) + 1
        created = Order.model_validate({**fields, "order_id": order_id}, strict=True).model_dump(exclude={"delivery"})
        stored = {**created, "cart_consumption": receipt} if receipt is not None else created
        updated = [*records, stored]
        _validate_records(updated)
        return updated, created

    return update_json(_path(), append)


def update_order(order_id: int, change: Callable[[dict], dict]) -> dict:
    """Replace one stored order with change(deep_copy_of_record) in one transaction; return it without cart_consumption.

    change runs inside the storage lock, so a check it makes against the current
    record cannot be invalidated by a concurrent update. If it raises, nothing is written.
    """
    def replace(records):
        _validate_records(records)
        index = next((i for i, record in enumerate(records) if record["order_id"] == order_id), None)
        if index is None:
            raise OrderRecordNotFoundError("Order not found")
        old = records[index]
        new = change(copy.deepcopy(old))
        _check_snapshot(old, new)
        updated = [*records[:index], new, *records[index + 1:]]
        _validate_records(updated)
        _check_delivery_history(old, new)
        return updated, _public(new)

    return update_json(_path(), replace)


def create_delivery(order_id: int, check: Callable[[dict], None]) -> tuple[dict, dict]:
    """Check eligibility and allocate a global delivery ID in one order-file transaction."""
    def append(records):
        _validate_records(records)
        index = next((i for i, record in enumerate(records) if record["order_id"] == order_id), None)
        if index is None:
            raise OrderRecordNotFoundError("Order not found")
        old = records[index]
        # Eligibility callbacks cannot mutate the stored snapshot as a side effect.
        check(copy.deepcopy(old))
        new = copy.deepcopy(old)
        delivery_id = max((d["delivery_id"] for r in records for d in r.get("deliveries", [])), default=0) + 1
        delivery = {"delivery_id": delivery_id, "driver_id": None, "driver_name": None,
                    "status": "pending", "status_history": [{"status": "pending", "at": utc_timestamp()}]}
        new["deliveries"] = [*new.get("deliveries", []), delivery]
        updated = [*records[:index], new, *records[index + 1:]]
        _check_snapshot(old, new)
        _validate_records(updated)
        return updated, (_public(new), delivery)

    return update_json(_path(), append)


def update_delivery(delivery_id: int, change: Callable[[dict, dict], None]) -> tuple[dict, dict]:
    """Change an order and its delivery atomically; a raising/invalid callback writes nothing."""
    def replace(records):
        _validate_records(records)
        index = next((i for i, record in enumerate(records)
                      if any(d["delivery_id"] == delivery_id for d in record.get("deliveries", []))), None)
        if index is None:
            raise DeliveryRecordNotFoundError("Delivery not found")
        old = records[index]
        new = copy.deepcopy(old)
        delivery = next(d for d in new["deliveries"] if d["delivery_id"] == delivery_id)
        change(new, delivery)
        # A callback may replace the whole list, including the original delivery object.
        delivery = next((d for d in new["deliveries"] if d["delivery_id"] == delivery_id), None)
        if delivery is None:
            raise ValueError("An updated delivery must retain its ID and remain in the order")
        _check_snapshot(old, new)
        updated = [*records[:index], new, *records[index + 1:]]
        _validate_records(updated)
        _check_delivery_history(old, new)
        return updated, (_public(new), delivery)

    return update_json(_path(), replace)


def find_delivery(delivery_id: int) -> tuple[dict, dict] | None:
    """Read the containing order and delivery without recalculating historical fields."""
    for record in _records():
        for delivery in record.get("deliveries", []):
            if delivery["delivery_id"] == delivery_id:
                return _public(record), delivery
    return None
