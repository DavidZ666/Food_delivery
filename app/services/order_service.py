"""Order history and single-order reads (#92). Orders are stored snapshots, never recalculated."""
from app.core.errors import NotFoundError
from app.repositories import order_repo
from app.schemas.order import Order, OrderStatus
from app.services import customer_service, order_lifecycle
from app.services.order_snapshot import to_public_order


class OrderNotFoundError(NotFoundError):
    pass


def list_orders(customer_id: int) -> list[Order]:
    """Return the customer's orders in creation order; [] when there are none."""
    customer_service.get_customer(customer_id)
    records = sorted(order_repo.list_by_customer(customer_id), key=lambda record: record["order_id"])
    return [to_public_order(record) for record in records]


def get_order(customer_id: int, order_id: int) -> Order:
    """Return one of the customer's orders; another customer's order is not found."""
    customer_service.get_customer(customer_id)
    record = order_repo.get_by_id(order_id)
    if record is None or record["customer_id"] != customer_id:
        raise OrderNotFoundError("Order not found")
    return to_public_order(record)


def list_all_orders(status: OrderStatus | None = None, restaurant_id: int | None = None) -> list[Order]:
    """Return management's stored snapshots, sorted by ID, with intersecting filters."""
    records = order_repo.list_all()
    if status is not None:
        records = [record for record in records if record["status"] == status]
    if restaurant_id is not None:
        records = [record for record in records if record["restaurant_id"] == restaurant_id]
    return [to_public_order(record) for record in sorted(records, key=lambda record: record["order_id"])]


def get_any_order(order_id: int) -> Order:
    """Read an order for management, independently of the customer's current account."""
    record = order_repo.get_by_id(order_id)
    if record is None:
        raise order_repo.OrderRecordNotFoundError("Order not found")
    return to_public_order(record)


def advance_order(order_id: int, target: str) -> Order:
    """Check and apply the management transition inside the storage transaction."""
    return order_lifecycle.transition_order(order_id, target, "management")


def cancel_order_for_customer(customer_id: int, order_id: int) -> Order:
    """Cancel the customer's own placed order; another customer's order is not found."""
    customer_service.get_customer(customer_id)

    def change(record: dict) -> dict:
        # Checked inside the storage transaction, before revealing the order's status.
        if record["customer_id"] != customer_id:
            raise OrderNotFoundError("Order not found")
        return order_lifecycle.apply_transition(record, "cancelled", "customer")

    return to_public_order(order_repo.update_order(order_id, change))


def cancel_order_for_management(order_id: int) -> Order:
    """Cancel a placed or preparing order for management inside the storage transaction."""
    return order_lifecycle.transition_order(order_id, "cancelled", "management")
