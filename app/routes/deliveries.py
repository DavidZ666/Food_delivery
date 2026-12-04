"""Delivery dispatch and driver reads (#151); business rules live in delivery_service."""
from typing import Annotated

from fastapi import APIRouter, Body, Depends, Path, Query

from app.core.api_contract import STORAGE_FAILURE, json_response
from app.core.auth import require_admin, require_driver, require_driver_or_admin
from app.schemas.customer import CustomerRead
from app.schemas.delivery import Delivery, DeliveryStatus, DriverAssignment, DriverRead
from app.schemas.error import ErrorResponse
from app.services import delivery_service


router = APIRouter(tags=["Deliveries"])
ADMIN = [Depends(require_admin)]
OrderId = Annotated[int, Path(gt=0, description="Stored order ID.", examples=[1])]
DeliveryId = Annotated[int, Path(gt=0, description="Delivery ID, unique across all orders.", examples=[1])]

ADDRESS = {"address": "1 Main St", "city": "Kelowna", "province": "BC", "postal_code": "V1V 1V1"}
PENDING_EXAMPLE = {
    "delivery_id": 1, "order_id": 1, "restaurant_id": 101, "restaurant_name": "Testaurant",
    "delivery_address": ADDRESS, "driver_id": None, "driver_name": None, "status": "pending",
    "status_history": [{"status": "pending", "at": "2026-12-02T06:10:00Z"}],
}
ASSIGNED_EXAMPLE = {
    **PENDING_EXAMPLE, "driver_id": 4, "driver_name": "Dana Driver", "status": "assigned",
    "status_history": [
        {"status": "pending", "at": "2026-12-02T06:10:00Z"},
        {"status": "assigned", "at": "2026-12-02T06:11:00Z"},
    ],
}
DRIVER_EXAMPLE = {"id": 4, "name": "Dana Driver", "phone": "250-555-0104"}

UNAUTHORIZED = {"model": ErrorResponse, **json_response(
    {"detail": "Invalid credentials"}, "Missing, invalid or expired bearer credentials.")}


def _forbidden(description):
    return {"model": ErrorResponse, **json_response({"detail": "Forbidden"}, description)}


def _error(detail, description):
    return {"model": ErrorResponse, **json_response({"detail": detail}, description)}


def _errors(detail_examples, description):
    examples = {name: {"value": {"detail": detail}} for name, detail in detail_examples.items()}
    return {"model": ErrorResponse, "description": description,
            "content": {"application/json": {"examples": examples}}}


ADMIN_ERRORS = {
    401: UNAUTHORIZED,
    403: _forbidden("Inactive account, or a role other than admin."),
    500: STORAGE_FAILURE,
}
DELIVERY_NOT_FOUND = _error("Delivery not found", "Unknown delivery ID.")
# openapi_extra augments FastAPI's generated HTTPValidationError schema (detail is a list).
VALIDATION = {"responses": {"422": {
    "description": "Invalid path, query or body fields; detail lists validation errors. Nothing is changed.",
}}}


@router.post(
    "/orders/{order_id}/deliveries", response_model=Delivery, status_code=201, dependencies=ADMIN,
    summary="Create a delivery for a ready order",
    description=(
        "Administrators create a pending, unassigned delivery for an order in ready_for_pickup. "
        "The eligibility check, global delivery ID allocation and write happen in one atomic order-file "
        "update. The order's status is not changed. Restaurant name and delivery address come from the "
        "order's checkout snapshot. A cancelled earlier delivery does not block a new one."
    ),
    responses={
        201: json_response(PENDING_EXAMPLE, "The new pending delivery."), **ADMIN_ERRORS,
        404: _error("Order not found", "Unknown order ID."),
        409: _errors(
            {"notReady": "Order is not ready for pickup", "activeDelivery": "Order already has an active delivery"},
            "The order is not ready_for_pickup, or already has a pending, assigned or picked_up delivery; "
            "storage is unchanged."),
    },
    openapi_extra=VALIDATION,
)
def create_delivery(order_id: OrderId):
    return delivery_service.create_delivery(order_id)


@router.get(
    "/deliveries", response_model=list[Delivery], dependencies=ADMIN,
    summary="List deliveries",
    description=(
        "Administrators read every delivery across all orders, sorted by ascending delivery_id. "
        "The optional status filter accepts pending, assigned, picked_up, delivered or cancelled; "
        "no matches returns []."
    ),
    responses={200: json_response([ASSIGNED_EXAMPLE]), **ADMIN_ERRORS},
    openapi_extra=VALIDATION,
)
def list_deliveries(
    status: Annotated[DeliveryStatus | None, Query(description="Filter by current delivery status.",
                                                   examples=["pending"])] = None,
):
    return delivery_service.list_deliveries(status)


@router.get(
    "/deliveries/{delivery_id}", response_model=Delivery,
    summary="Retrieve a delivery",
    description=(
        "Administrators can read any delivery; a driver can read only a delivery currently assigned to "
        "them. Unknown IDs return 404 for both roles."
    ),
    responses={
        200: json_response(ASSIGNED_EXAMPLE), 401: UNAUTHORIZED,
        403: _forbidden("Inactive account, a role other than driver or admin, or a driver who is not "
                        "assigned to this delivery."),
        404: DELIVERY_NOT_FOUND, 500: STORAGE_FAILURE,
    },
    openapi_extra=VALIDATION,
)
def get_delivery(
    delivery_id: DeliveryId,
    actor: Annotated[CustomerRead, Depends(require_driver_or_admin)],
):
    return delivery_service.get_delivery(delivery_id, actor)


@router.put(
    "/deliveries/{delivery_id}/driver", response_model=Delivery, dependencies=ADMIN,
    summary="Assign or reassign a driver",
    description=(
        "Administrators assign an active driver to a pending or assigned delivery. The driver's current "
        "name is copied as driver_name and is not updated by later profile changes. Each assignment, "
        "including a reassignment, appends an assigned history entry. The order status is not changed."
    ),
    responses={
        200: json_response(ASSIGNED_EXAMPLE), **ADMIN_ERRORS,
        404: _errors({"delivery": "Delivery not found", "driver": "Driver not found"},
                     "Unknown delivery ID or driver account ID; storage is unchanged."),
        409: _errors(
            {"notDriver": "Account is not an active driver", "notAssignable": "Delivery can no longer be assigned"},
            "The account is inactive or not a driver, or the delivery is picked_up, delivered or cancelled; "
            "storage is unchanged."),
    },
    openapi_extra=VALIDATION,
)
def assign_driver(
    delivery_id: DeliveryId,
    payload: Annotated[DriverAssignment, Body(openapi_examples={
        "assignDriver": {"summary": "Assign driver account 4", "value": {"driver_id": 4}},
    })],
):
    return delivery_service.assign_driver(delivery_id, payload.driver_id)


@router.get(
    "/drivers", response_model=list[DriverRead], dependencies=ADMIN,
    summary="List active drivers",
    description=(
        "Administrators list active driver accounts in ascending ID with only id, name and phone, "
        "for choosing whom to assign. Inactive drivers and other roles are excluded."
    ),
    responses={200: json_response([DRIVER_EXAMPLE]), **ADMIN_ERRORS},
)
def list_drivers():
    return delivery_service.list_active_drivers()


@router.get(
    "/drivers/me/deliveries", response_model=list[Delivery],
    summary="List my assigned deliveries",
    description=(
        "A driver reads the deliveries currently assigned to them, in any status, sorted by ascending "
        "delivery_id. A delivery reassigned to another driver no longer appears."
    ),
    responses={
        200: json_response([ASSIGNED_EXAMPLE]), 401: UNAUTHORIZED,
        403: _forbidden("Inactive account, or a role other than driver."), 500: STORAGE_FAILURE,
    },
)
def list_my_deliveries(driver: Annotated[CustomerRead, Depends(require_driver)]):
    return delivery_service.list_driver_deliveries(driver.id)
