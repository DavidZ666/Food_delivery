"""Order history and single-order reads (#92). Orders are stored snapshots, never recalculated."""
from app.repositories import order_repo
from app.schemas.order import Order, OrderRecord, OrderStatus
from app.services import customer_service, order_lifecycle


class OrderNotFoundError(LookupError):
    pass


def _snapshot(record: dict) -> Order:
    # Stored records may carry extra metadata; return only the published fields.
    return Order.model_validate(OrderRecord.model_validate(record).model_dump(exclude={"cart_consumption"}))


def list_orders(customer_id: int) -> list[Order]:
    """Return the customer's orders in creation order; [] when there are none."""
    customer_service.get_customer(customer_id)
    records = sorted(order_repo.list_by_customer(customer_id), key=lambda record: record["order_id"])
    return [_snapshot(record) for record in records]


def get_order(customer_id: int, order_id: int) -> Order:
    """Return one of the customer's orders; another customer's order is not found."""
    customer_service.get_customer(customer_id)
    record = order_repo.get_by_id(order_id)
    if record is None or record["customer_id"] != customer_id:
        raise OrderNotFoundError("Order not found")
    return _snapshot(record)


def list_all_orders(status: OrderStatus | None = None, restaurant_id: int | None = None) -> list[Order]:
    """Return management's stored snapshots, sorted by ID, with intersecting filters."""
    records = order_repo.list_all()
    if status is not None:
        records = [record for record in records if record["status"] == status]
    if restaurant_id is not None:
        records = [record for record in records if record["restaurant_id"] == restaurant_id]
    return [_snapshot(record) for record in sorted(records, key=lambda record: record["order_id"])]


def get_any_order(order_id: int) -> Order:
    """Read an order for management, independently of the customer's current account."""
    record = order_repo.get_by_id(order_id)
    if record is None:
        raise order_repo.OrderRecordNotFoundError("Order not found")
    return _snapshot(record)


def advance_order(order_id: int, target: str) -> Order:
    """Check and apply the management transition inside the storage transaction."""
    return order_lifecycle.transition_order(order_id, target, "management")
