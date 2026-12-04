"""Management order reads, progression and cancellation; business rules live in the services."""
from typing import Annotated

from fastapi import APIRouter, Body, Depends, Path, Query

from app.core.api_contract import STORAGE_FAILURE, json_response
from app.core.auth import require_management
from app.schemas.error import ErrorResponse
from app.schemas.order import Order, OrderStatus, OrderStatusUpdate
from app.services import order_service


router = APIRouter(tags=["Order management"])
MANAGEMENT = [Depends(require_management)]
OrderId = Annotated[int, Path(gt=0, description="Stored order ID.", examples=[1])]

ORDER_EXAMPLE = {
    "order_id": 1, "customer_id": 2, "restaurant_id": 101,
    "delivery_address": {
        "address": "1 Main St", "city": "Kelowna", "province": "BC", "postal_code": "V1V 1V1",
    },
    "items": [{"product_id": 1, "name": "Taco", "unit_price": 5.0, "quantity": 2, "line_total": 10.0}],
    "subtotal": 10.0, "total": 10.0, "status": "preparing", "created_at": "2026-12-02T06:00:00Z",
    "status_history": [
        {"status": "placed", "at": "2026-12-02T06:00:00Z"},
        {"status": "preparing", "at": "2026-12-02T06:01:00Z"},
    ],
}
CANCELLED_EXAMPLE = {
    **ORDER_EXAMPLE, "status": "cancelled",
    "status_history": [*ORDER_EXAMPLE["status_history"], {"status": "cancelled", "at": "2026-12-02T06:05:00Z"}],
}
COMMON_ERRORS = {
    401: {"model": ErrorResponse, **json_response(
        {"detail": "Invalid credentials"}, "Missing, invalid or expired bearer credentials.")},
    403: {"model": ErrorResponse, **json_response(
        {"detail": "Forbidden"}, "Inactive account, or a role other than restaurant_owner or admin.")},
    500: STORAGE_FAILURE,
}
NOT_FOUND = {"model": ErrorResponse, **json_response({"detail": "Order not found"}, "Unknown order ID.")}
# openapi_extra augments FastAPI's generated HTTPValidationError schema (detail is a list).
VALIDATION = {"responses": {"422": {
    "description": "Invalid path, query or body fields; detail lists validation errors. No order is changed.",
}}}


@router.get(
    "/orders", response_model=list[Order], dependencies=MANAGEMENT,
    summary="List orders for management",
    description=(
        "Restaurant owners and administrators can read all stored order snapshots, sorted by ascending "
        "order_id. Optional status and restaurant_id filters are combined with AND; no matches returns []. "
        "Owners are not restricted to their own restaurants. No snapshot is recalculated."
    ),
    responses={200: json_response([ORDER_EXAMPLE]), **COMMON_ERRORS},
    openapi_extra=VALIDATION,
)
def list_orders(
    status: Annotated[OrderStatus | None, Query(description="Filter by current order status.", examples=["placed"])] = None,
    restaurant_id: Annotated[int | None, Query(gt=0, description="Filter by restaurant ID.", examples=[101])] = None,
):
    return order_service.list_all_orders(status, restaurant_id)


@router.get(
    "/orders/{order_id}", response_model=Order, dependencies=MANAGEMENT,
    summary="Retrieve an order for management",
    description=(
        "Return a stored order snapshot, including status history, for any customer. "
        "Only active restaurant owners and administrators may access it. Unknown IDs return 404."
    ),
    responses={200: json_response(ORDER_EXAMPLE), **COMMON_ERRORS, 404: NOT_FOUND},
    openapi_extra=VALIDATION,
)
def get_order(order_id: OrderId):
    return order_service.get_any_order(order_id)


@router.post(
    "/orders/{order_id}/status", response_model=Order, dependencies=MANAGEMENT,
    summary="Advance an order for management",
    description=(
        "Move placed to preparing, or preparing to ready_for_pickup, and append a timestamped history entry "
        "in one atomic update. Skipped or repeated transitions and changes to terminal orders return 409 "
        "without writing. Only active restaurant owners and administrators may advance orders. "
        "Cancellation and delivery statuses are not accepted by this endpoint."
    ),
    responses={
        200: json_response(ORDER_EXAMPLE), **COMMON_ERRORS, 404: NOT_FOUND,
        409: {"model": ErrorResponse, **json_response(
            {"detail": "Cannot change order status from placed to ready_for_pickup"},
            "The current order status does not permit the requested transition; storage is unchanged.")},
    },
    openapi_extra=VALIDATION,
)
def advance_order(
    order_id: OrderId,
    payload: Annotated[OrderStatusUpdate, Body(openapi_examples={
        "startPreparing": {"summary": "Start preparing a placed order", "value": {"status": "preparing"}},
        "markReady": {"summary": "Mark a preparing order ready", "value": {"status": "ready_for_pickup"}},
    })],
):
    return order_service.advance_order(order_id, payload.status)


@router.post(
    "/orders/{order_id}/cancel", response_model=Order, dependencies=MANAGEMENT,
    summary="Cancel an order for management",
    description=(
        "Cancel a placed or preparing order and append a timestamped cancelled history entry in one atomic "
        "update. No request body. Orders that are ready_for_pickup (including any with an active delivery), "
        "out_for_delivery, delivered or already cancelled return 409 without writing. Only active restaurant "
        "owners and administrators may cancel through this route."
    ),
    responses={
        200: json_response(CANCELLED_EXAMPLE), **COMMON_ERRORS, 404: NOT_FOUND,
        409: {"model": ErrorResponse, **json_response(
            {"detail": "Cannot change order status from ready_for_pickup to cancelled"},
            "The order is past preparing or already terminal; storage is unchanged.")},
    },
    openapi_extra=VALIDATION,
)
def cancel_order(order_id: OrderId):
    return order_service.cancel_order_for_management(order_id)
