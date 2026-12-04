"""Read-only admin reports (#157); calculations live in app/services/report_service.py."""
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.api_contract import STORAGE_FAILURE, json_response
from app.core.auth import require_admin
from app.schemas.error import ErrorResponse
from app.schemas.report import MenuItemPopularity, OrderStatusCount, RestaurantRevenue
from app.services import report_service


router = APIRouter(prefix="/reports", tags=["Reports"], dependencies=[Depends(require_admin)])

REVENUE_EXAMPLE = [
    {"restaurant_id": 102, "restaurant_name": "McTest", "delivered_orders": 1, "revenue": 12.1},
    {"restaurant_id": 101, "restaurant_name": "Testaurant", "delivered_orders": 2, "revenue": 11.25},
]
TOP_ITEMS_EXAMPLE = [
    {"product_id": 1, "name": "Taco", "quantity": 5, "order_count": 2},
    {"product_id": 3, "name": "Bowl", "quantity": 2, "order_count": 1},
    {"product_id": 2, "name": "Soda", "quantity": 2, "order_count": 2},
]
STATUS_EXAMPLE = [
    {"status": "placed", "count": 1}, {"status": "preparing", "count": 1},
    {"status": "ready_for_pickup", "count": 0}, {"status": "out_for_delivery", "count": 0},
    {"status": "delivered", "count": 3}, {"status": "cancelled", "count": 1},
]
COMMON_ERRORS = {
    401: {"model": ErrorResponse, **json_response(
        {"detail": "Invalid credentials"}, "Missing, invalid or expired bearer credentials.")},
    403: {"model": ErrorResponse, **json_response(
        {"detail": "Forbidden"}, "Inactive account, or any role other than admin.")},
    500: STORAGE_FAILURE,
}
READ_ONLY = (
    " Reports are computed from stored order snapshots on every request; they never read the live "
    "menu or restaurant records and never write storage. Only active administrators may read them."
)


@router.get(
    "/revenue-by-restaurant", response_model=list[RestaurantRevenue],
    summary="Revenue by restaurant",
    description=(
        "Sum the stored total of every delivered order per restaurant. Cancelled and in-progress orders "
        "never count, and restaurants without a delivered order are omitted, so no deliveries returns []. "
        "revenue is summed in cents and rounded to 2 decimals. Rows are sorted by revenue descending, "
        "ties by ascending restaurant_id. restaurant_name is the snapshot from that restaurant's newest "
        "(highest order_id) order of any status that has one, else \"Restaurant #<restaurant_id>\"." + READ_ONLY
    ),
    responses={200: json_response(REVENUE_EXAMPLE), **COMMON_ERRORS},
)
def revenue_by_restaurant():
    return report_service.get_revenue_report()


@router.get(
    "/top-menu-items", response_model=list[MenuItemPopularity],
    summary="Most-ordered menu items",
    description=(
        "Rank items by product_id across all non-cancelled orders (any other status counts). quantity is "
        "the summed item quantity and order_count the number of orders containing the item. Rows are "
        "sorted by quantity descending, ties by ascending product_id, and the first `limit` rows are "
        "returned; no orders returns []. name is the snapshot from the newest order of any status "
        "containing the item, so deleted or renamed menu items are still reported." + READ_ONLY
    ),
    responses={200: json_response(TOP_ITEMS_EXAMPLE), **COMMON_ERRORS},
    # openapi_extra augments FastAPI's generated HTTPValidationError schema (detail is a list).
    openapi_extra={"responses": {"422": {
        "description": "limit is not an integer from 1 to 100; detail lists validation errors.",
    }}},
)
def top_menu_items(
    limit: Annotated[int, Query(ge=1, le=100, description="Maximum number of rows (1-100).", examples=[10])] = 10,
):
    return report_service.get_top_items_report(limit)


@router.get(
    "/order-status-counts", response_model=list[OrderStatusCount],
    summary="Order counts by status",
    description=(
        "Count stored orders by current status. Every status is always listed once, in lifecycle order "
        "(placed, preparing, ready_for_pickup, out_for_delivery, delivered, cancelled), with 0 when no "
        "order has it." + READ_ONLY
    ),
    responses={200: json_response(STATUS_EXAMPLE), **COMMON_ERRORS},
)
def order_status_counts():
    return report_service.get_status_report()
