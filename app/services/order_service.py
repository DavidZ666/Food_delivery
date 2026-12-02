"""Order history and single-order reads (#92). Orders are stored snapshots, never recalculated."""
from app.repositories import order_repo
from app.schemas.order import Order
from app.services import customer_service
from app.services.order_snapshot import to_public_order


class OrderNotFoundError(LookupError):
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
