"""Delivery dispatch (#151): create deliveries, assign drivers and read them.

Deliveries are stored inside their order (see order_repo), so every state check
runs inside the order-file transaction and a failed check writes nothing.
Dispatch never changes the order: it stays ready_for_pickup until pickup (#153).
"""
from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.repositories import customer_repo, order_repo
from app.schemas.customer import CustomerRead
from app.schemas.delivery import ACTIVE_DELIVERY_STATUSES, Delivery, DeliveryStatus, DriverRead
from app.schemas.timestamps import utc_timestamp


ASSIGNABLE_DELIVERY_STATUSES = frozenset({"pending", "assigned"})


class OrderNotReadyForPickupError(ConflictError):
    def __init__(self):
        super().__init__("Order is not ready for pickup")


class ActiveDeliveryExistsError(ConflictError):
    def __init__(self):
        super().__init__("Order already has an active delivery")


class DriverNotFoundError(NotFoundError):
    def __init__(self):
        super().__init__("Driver not found")


class NotAnActiveDriverError(ConflictError):
    def __init__(self):
        super().__init__("Account is not an active driver")


class DeliveryNotAssignableError(ConflictError):
    def __init__(self):
        super().__init__("Delivery can no longer be assigned")


def to_delivery(order: dict, delivery: dict) -> Delivery:
    """Build the public read model from a stored order and one of its embedded deliveries.

    The restaurant name and address come from the order's checkout snapshot, and
    the driver name from the assignment snapshot; nothing is looked up again.
    """
    return Delivery.model_validate({
        "delivery_id": delivery["delivery_id"],
        "order_id": order["order_id"],
        "restaurant_id": order["restaurant_id"],
        "restaurant_name": order.get("restaurant_name"),
        "delivery_address": order["delivery_address"],
        "driver_id": delivery.get("driver_id"),
        "driver_name": delivery.get("driver_name"),
        "status": delivery["status"],
        "status_history": delivery["status_history"],
    }, strict=True)


def _all_deliveries() -> list[Delivery]:
    deliveries = [to_delivery(order, delivery)
                  for order in order_repo.list_all() for delivery in order.get("deliveries", [])]
    return sorted(deliveries, key=lambda delivery: delivery.delivery_id)


def _require_ready_without_active_delivery(order: dict) -> None:
    if order["status"] != "ready_for_pickup":
        raise OrderNotReadyForPickupError()
    if any(delivery["status"] in ACTIVE_DELIVERY_STATUSES for delivery in order.get("deliveries", [])):
        raise ActiveDeliveryExistsError()


def create_delivery(order_id: int) -> Delivery:
    """Create a pending, unassigned delivery for a ready_for_pickup order.

    Raises OrderRecordNotFoundError (404), OrderNotReadyForPickupError or
    ActiveDeliveryExistsError (409). The check and the write share one transaction.
    """
    order, delivery = order_repo.create_delivery(order_id, _require_ready_without_active_delivery)
    return to_delivery(order, delivery)


def _active_driver(driver_id: int) -> dict:
    account = customer_repo.get_by_id(driver_id)
    if account is None:
        raise DriverNotFoundError()
    if account["role"] != "driver" or not account["is_active"]:
        raise NotAnActiveDriverError()
    return account


def assign_driver(delivery_id: int, driver_id: int) -> Delivery:
    """Assign or reassign a pending/assigned delivery to an active driver.

    The driver's current name is copied as a snapshot and an "assigned" history
    entry is appended (again on reassignment). The order status is unchanged.
    Raises DriverNotFoundError / DeliveryRecordNotFoundError (404),
    NotAnActiveDriverError or DeliveryNotAssignableError (409).
    """
    driver = _active_driver(driver_id)

    def change(_order: dict, delivery: dict) -> None:
        if delivery["status"] not in ASSIGNABLE_DELIVERY_STATUSES:
            raise DeliveryNotAssignableError()
        delivery.update(driver_id=driver["id"], driver_name=driver["name"], status="assigned")
        delivery["status_history"].append({"status": "assigned", "at": utc_timestamp()})

    order, delivery = order_repo.update_delivery(delivery_id, change)
    return to_delivery(order, delivery)


def find_delivery(delivery_id: int) -> Delivery:
    """Return any delivery by ID, or raise DeliveryRecordNotFoundError (404)."""
    found = order_repo.find_delivery(delivery_id)
    if found is None:
        raise order_repo.DeliveryRecordNotFoundError("Delivery not found")
    return to_delivery(*found)


def get_delivery(delivery_id: int, actor: CustomerRead) -> Delivery:
    """Read a delivery as an admin, or as the driver currently assigned to it.

    An unknown ID is 404 for every caller; a driver reading a delivery that is not
    assigned to them gets ForbiddenError (403).
    """
    delivery = find_delivery(delivery_id)
    if actor.role == "admin" or (actor.role == "driver" and delivery.driver_id == actor.id):
        return delivery
    raise ForbiddenError("Forbidden")


def list_deliveries(status: DeliveryStatus | None = None) -> list[Delivery]:
    """All deliveries in ascending delivery_id, optionally only those with status."""
    return [delivery for delivery in _all_deliveries() if status is None or delivery.status == status]


def list_driver_deliveries(driver_id: int) -> list[Delivery]:
    """Deliveries currently assigned to driver_id, in ascending delivery_id, in any status."""
    return [delivery for delivery in _all_deliveries() if delivery.driver_id == driver_id]


def list_active_drivers() -> list[DriverRead]:
    """Active driver accounts in ascending ID, without private account fields."""
    drivers = [account for account in customer_repo.list_all()
               if account["role"] == "driver" and account["is_active"]]
    return [DriverRead(id=account["id"], name=account["name"], phone=account["phone"])
            for account in sorted(drivers, key=lambda account: account["id"])]
