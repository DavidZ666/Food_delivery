"""Report calculations (#157) as pure functions over hand-written stored order dicts."""
import pytest

from app.services import report_service
from app.services.report_service import order_status_counts, revenue_by_restaurant, top_menu_items


def item(product_id, name, quantity, unit_price=5.0):
    return {"product_id": product_id, "name": name, "unit_price": unit_price,
            "quantity": quantity, "line_total": round(unit_price * quantity, 2)}


def order(order_id, status, restaurant_id=101, total=10.0, items=None, name=None, legacy=False):
    record = {"order_id": order_id, "customer_id": 2, "restaurant_id": restaurant_id,
              "items": items or [item(1, "Taco", 2)], "subtotal": total, "total": total,
              "status": status}
    if not legacy:
        record["restaurant_name"] = name if name is not None else f"Name {restaurant_id}"
    return record


def dump(rows):
    return [row.model_dump() for row in rows]


def test_empty_input_gives_empty_reports_and_zero_counts():
    assert revenue_by_restaurant([]) == []
    assert top_menu_items([], 10) == []
    assert dump(order_status_counts([])) == [
        {"status": status, "count": 0} for status in
        ("placed", "preparing", "ready_for_pickup", "out_for_delivery", "delivered", "cancelled")
    ]


def test_revenue_counts_only_delivered_orders():
    orders = [
        order(1, "delivered", total=12.5),
        order(2, "cancelled", total=100.0),
        order(3, "placed", total=40.0),
        order(4, "out_for_delivery", total=30.0),
        order(5, "delivered", total=7.5),
        order(6, "cancelled", restaurant_id=102, total=99.0),
        order(7, "preparing", restaurant_id=103, total=5.0),
    ]
    assert dump(revenue_by_restaurant(orders)) == [
        {"restaurant_id": 101, "restaurant_name": "Name 101", "delivered_orders": 2, "revenue": 20.0},
    ]


def test_revenue_sums_in_cents_without_float_drift():
    orders = [order(1, "delivered", total=0.1), order(2, "delivered", total=0.2),
              order(3, "delivered", restaurant_id=102, total=0.3)]
    assert 0.1 + 0.2 != 0.3  # the naive float sum would break the tie below
    rows = dump(revenue_by_restaurant(orders))
    assert [row["revenue"] for row in rows] == [0.3, 0.3]
    assert [row["restaurant_id"] for row in rows] == [101, 102]


def test_revenue_ties_break_by_restaurant_id_and_sort_descending():
    orders = [
        order(1, "delivered", restaurant_id=105, total=10.0),
        order(2, "delivered", restaurant_id=103, total=25.0),
        order(3, "delivered", restaurant_id=102, total=10.0),
        order(4, "delivered", restaurant_id=104, total=5.0),
    ]
    assert [(row.restaurant_id, row.revenue) for row in revenue_by_restaurant(orders)] == [
        (103, 25.0), (102, 10.0), (105, 10.0), (104, 5.0),
    ]


def test_renamed_restaurant_uses_newest_snapshot_name_of_any_status():
    # Storage order is deliberately not ID order.
    orders = [
        order(9, "delivered", name="Middle Name"),
        order(3, "delivered", name="Old Name"),
        order(15, "placed", name="New Name"),
        order(12, "cancelled", name="Cancelled Name"),
        order(20, "delivered", restaurant_id=102, name="Other"),
    ]
    rows = revenue_by_restaurant(orders)
    assert [(row.restaurant_id, row.restaurant_name, row.delivered_orders) for row in rows] == [
        (101, "New Name", 2), (102, "Other", 1),
    ]
    # A cancelled order can still be the newest snapshot; it labels but never counts.
    [row] = revenue_by_restaurant(orders[:2] + [order(30, "cancelled", name="Latest Name")])
    assert row.restaurant_name == "Latest Name" and row.revenue == 20.0


def test_legacy_orders_without_restaurant_name():
    only_legacy = [order(1, "delivered", restaurant_id=7, legacy=True),
                   order(2, "delivered", restaurant_id=8, name=None, legacy=True)]
    only_legacy[1]["restaurant_name"] = None
    assert [row.restaurant_name for row in revenue_by_restaurant(only_legacy)] == [
        "Restaurant #7", "Restaurant #8",
    ]
    # A newer legacy order does not hide an older order's snapshot name.
    mixed = [order(1, "delivered", name="Snapshot Name"), order(2, "delivered", legacy=True)]
    [row] = revenue_by_restaurant(mixed)
    assert row.restaurant_name == "Snapshot Name" and row.revenue == 20.0


def test_top_items_skip_cancelled_and_count_quantities_and_orders():
    orders = [
        order(1, "placed", items=[item(1, "Taco", 2), item(2, "Burrito", 1)]),
        order(2, "delivered", items=[item(1, "Taco", 3)]),
        order(3, "cancelled", items=[item(2, "Burrito", 50), item(3, "Nachos", 4)]),
        order(4, "out_for_delivery", restaurant_id=102, items=[item(4, "Fries", 1)]),
    ]
    assert dump(top_menu_items(orders, 10)) == [
        {"product_id": 1, "name": "Taco", "quantity": 5, "order_count": 2},
        {"product_id": 2, "name": "Burrito", "quantity": 1, "order_count": 1},
        {"product_id": 4, "name": "Fries", "quantity": 1, "order_count": 1},
    ]


def test_top_items_ties_break_by_product_id_and_limit_applies_after_sorting():
    orders = [order(1, "placed", items=[item(9, "Nine", 2), item(4, "Four", 2), item(7, "Seven", 5),
                                         item(2, "Two", 1)])]
    rows = top_menu_items(orders, 10)
    assert [(row.product_id, row.quantity) for row in rows] == [(7, 5), (4, 2), (9, 2), (2, 1)]
    assert [row.product_id for row in top_menu_items(orders, 2)] == [7, 4]
    assert [row.product_id for row in top_menu_items(orders, 1)] == [7]


def test_deleted_or_renamed_item_reported_by_newest_snapshot_name():
    # Product 5 no longer exists anywhere; reports never read the live menu.
    orders = [
        order(8, "delivered", items=[item(5, "Spicy Taco", 1)]),
        order(2, "delivered", items=[item(5, "Taco", 1)]),
        order(10, "cancelled", items=[item(5, "Newest Taco", 9), item(6, "Only Cancelled", 1)]),
    ]
    assert dump(top_menu_items(orders, 10)) == [
        {"product_id": 5, "name": "Newest Taco", "quantity": 2, "order_count": 2},
    ]
    assert dump(top_menu_items(orders[:2], 10)) == [
        {"product_id": 5, "name": "Spicy Taco", "quantity": 2, "order_count": 2},
    ]


def test_status_counts_follow_lifecycle_order_with_zeros():
    orders = [order(1, "cancelled"), order(2, "placed"), order(3, "placed"), order(4, "delivered")]
    assert dump(order_status_counts(orders)) == [
        {"status": "placed", "count": 2},
        {"status": "preparing", "count": 0},
        {"status": "ready_for_pickup", "count": 0},
        {"status": "out_for_delivery", "count": 0},
        {"status": "delivered", "count": 1},
        {"status": "cancelled", "count": 1},
    ]


def test_pure_functions_do_not_mutate_input():
    orders = [order(1, "delivered", items=[item(1, "Taco", 2)]), order(2, "cancelled", legacy=True)]
    snapshot = [dict(record, items=[dict(entry) for entry in record["items"]]) for record in orders]
    revenue_by_restaurant(orders)
    top_menu_items(orders, 1)
    order_status_counts(orders)
    assert orders == snapshot


@pytest.mark.parametrize("wrapper,args,pure", [
    ("get_revenue_report", (), "revenue_by_restaurant"),
    ("get_top_items_report", (3,), "top_menu_items"),
    ("get_status_report", (), "order_status_counts"),
])
def test_wrappers_read_orders_once(monkeypatch, wrapper, args, pure):
    calls = []
    stored = [order(1, "delivered")]

    def list_all():
        calls.append(1)
        return stored

    monkeypatch.setattr(report_service.order_repo, "list_all", list_all)
    expected = getattr(report_service, pure)(stored, *args)
    assert getattr(report_service, wrapper)(*args) == expected
    assert len(calls) == 1
