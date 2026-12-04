"""Read-only reports (#157) computed from stored order snapshots; nothing is cached or written.

The calculations are pure functions over stored order dicts so they can be tested
without storage. They never read the live menu or restaurant records, so later
renames, price changes and deletions do not change past figures.
"""
from collections import Counter
from typing import get_args

from app.repositories import order_repo
from app.schemas.order import OrderStatus
from app.schemas.report import MenuItemPopularity, OrderStatusCount, RestaurantRevenue

LIFECYCLE_ORDER: tuple[str, ...] = get_args(OrderStatus)


def _cents(amount: float) -> int:
    # Stored totals are already rounded to cents; summing integers avoids float drift.
    return round(amount * 100)


def _newest_names(pairs) -> dict[int, str]:
    """Map each key to the name from its highest order_id; falsy names are skipped."""
    names: dict[int, tuple[int, str]] = {}
    for key, order_id, name in pairs:
        if name and (key not in names or order_id > names[key][0]):
            names[key] = (order_id, name)
    return {key: name for key, (_, name) in names.items()}


def revenue_by_restaurant(orders: list[dict]) -> list[RestaurantRevenue]:
    """Delivered orders only, grouped by restaurant; sorted by revenue desc, then restaurant_id."""
    # Labels come from the newest order of any status that carries a snapshot name.
    names = _newest_names((order["restaurant_id"], order["order_id"], order.get("restaurant_name"))
                          for order in orders)
    groups: dict[int, dict] = {}
    for order in orders:
        if order["status"] != "delivered":
            continue
        group = groups.setdefault(order["restaurant_id"], {"cents": 0, "count": 0})
        group["cents"] += _cents(order["total"])
        group["count"] += 1
    ranked = sorted(groups.items(), key=lambda pair: (-pair[1]["cents"], pair[0]))
    return [
        RestaurantRevenue(
            restaurant_id=restaurant_id,
            restaurant_name=names.get(restaurant_id, f"Restaurant #{restaurant_id}"),
            delivered_orders=group["count"],
            revenue=group["cents"] / 100,
        )
        for restaurant_id, group in ranked
    ]


def top_menu_items(orders: list[dict], limit: int) -> list[MenuItemPopularity]:
    """Non-cancelled orders; sorted by quantity desc, then product_id; the first `limit` rows."""
    if limit < 1:
        raise ValueError("limit must be at least 1")
    names = _newest_names((item["product_id"], order["order_id"], item["name"])
                          for order in orders for item in order["items"])
    stats: dict[int, dict] = {}
    for order in orders:
        if order["status"] == "cancelled":
            continue
        for item in order["items"]:
            entry = stats.setdefault(item["product_id"], {"quantity": 0, "orders": set()})
            entry["quantity"] += item["quantity"]
            entry["orders"].add(order["order_id"])
    ranked = sorted(stats.items(), key=lambda pair: (-pair[1]["quantity"], pair[0]))
    return [
        MenuItemPopularity(product_id=product_id, name=names[product_id],
                           quantity=entry["quantity"], order_count=len(entry["orders"]))
        for product_id, entry in ranked[:limit]
    ]


def order_status_counts(orders: list[dict]) -> list[OrderStatusCount]:
    """One row per status in lifecycle order, including zero counts."""
    counts = Counter(order["status"] for order in orders)
    return [OrderStatusCount(status=status, count=counts[status]) for status in LIFECYCLE_ORDER]


def get_revenue_report() -> list[RestaurantRevenue]:
    return revenue_by_restaurant(order_repo.list_all())


def get_top_items_report(limit: int) -> list[MenuItemPopularity]:
    return top_menu_items(order_repo.list_all(), limit)


def get_status_report() -> list[OrderStatusCount]:
    return order_status_counts(order_repo.list_all())
