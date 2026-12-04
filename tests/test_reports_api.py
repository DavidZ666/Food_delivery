"""Admin report endpoints (#157), using real checkout and temporary JSON storage."""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.repositories import order_repo
from app.schemas.report import MenuItemPopularity, OrderStatusCount, RestaurantRevenue
from app.services.order_lifecycle import transition_order
from tests.test_delivery_storage import assign, complete, pickup, require_ready


REVENUE = "/reports/revenue-by-restaurant"
TOP_ITEMS = "/reports/top-menu-items"
STATUS_COUNTS = "/reports/order-status-counts"
PATHS = [REVENUE, TOP_ITEMS, STATUS_COUNTS]
MODELS = {REVENUE: RestaurantRevenue, TOP_ITEMS: MenuItemPopularity, STATUS_COUNTS: OrderStatusCount}
ZERO_COUNTS = [{"status": status, "count": 0} for status in
               ("placed", "preparing", "ready_for_pickup", "out_for_delivery", "delivered", "cancelled")]


@pytest.fixture
def admin(make_account, data_dir):
    _, headers = make_account("admin")
    return TestClient(app, headers=headers)


def storage_bytes(data_dir):
    return {path.name: path.read_bytes() for path in sorted(data_dir.iterdir())}


def deliver(order_id):
    transition_order(order_id, "preparing", "management")
    transition_order(order_id, "ready_for_pickup", "management")
    _, created = order_repo.create_delivery(order_id, require_ready)
    for change in (assign, pickup, complete):
        order_repo.update_delivery(created["delivery_id"], change)


def test_empty_store_returns_valid_empty_reports(admin, data_dir):
    (data_dir / "orders.json").write_text("[]", encoding="utf-8")
    assert admin.get(REVENUE).json() == []
    assert admin.get(TOP_ITEMS).json() == []
    assert admin.get(STATUS_COUNTS).json() == ZERO_COUNTS


def test_realistic_reports_after_checkout_progression_and_cancellation(
    admin, client, make_account, place_order, data_dir,
):
    delivered_a = place_order(items=(("Taco", 5.0, 2), ("Soda", 1.25, 1)), restaurant_id=101)
    delivered_b = place_order(items=(("Bowl", 12.1, 1),), restaurant_id=102)
    cancelled = place_order(items=(("Feast", 99.0, 3),), restaurant_id=101)
    in_progress = place_order(items=(("Bowl", 0.1, 2),), restaurant_id=102)
    deliver(delivered_a["order_id"])
    deliver(delivered_b["order_id"])
    transition_order(cancelled["order_id"], "cancelled", "customer")
    transition_order(in_progress["order_id"], "preparing", "management")

    # Later live-data changes never rewrite the report: rename restaurant 101 and
    # delete the delivered Taco from the menu.
    assert client.patch("/restaurants/101", json={"name": "Renamed Testaurant"}).status_code == 200
    taco_id = delivered_a["items"][0]["product_id"]
    assert client.delete(f"/restaurants/101/menu/{taco_id}").status_code == 204
    before = storage_bytes(data_dir)

    assert admin.get(REVENUE).json() == [
        {"restaurant_id": 102, "restaurant_name": "McTest", "delivered_orders": 1, "revenue": 12.1},
        {"restaurant_id": 101, "restaurant_name": "Testaurant", "delivered_orders": 1, "revenue": 11.25},
    ]
    soda_id = delivered_a["items"][1]["product_id"]
    big_bowl_id = delivered_b["items"][0]["product_id"]
    small_bowl_id = in_progress["items"][0]["product_id"]
    assert taco_id < soda_id < big_bowl_id < small_bowl_id
    items = admin.get(TOP_ITEMS).json()
    # The cancelled Feast is excluded; ties on quantity break by ascending product_id.
    assert items == [
        {"product_id": taco_id, "name": "Taco", "quantity": 2, "order_count": 1},
        {"product_id": small_bowl_id, "name": "Bowl", "quantity": 2, "order_count": 1},
        {"product_id": soda_id, "name": "Soda", "quantity": 1, "order_count": 1},
        {"product_id": big_bowl_id, "name": "Bowl", "quantity": 1, "order_count": 1},
    ]
    assert admin.get(f"{TOP_ITEMS}?limit=1").json() == items[:1]
    counts = {row["status"]: row["count"] for row in admin.get(STATUS_COUNTS).json()}
    assert counts == {"placed": 0, "preparing": 1, "ready_for_pickup": 0,
                      "out_for_delivery": 0, "delivered": 2, "cancelled": 1}
    assert storage_bytes(data_dir) == before


def test_same_product_aggregates_across_orders(admin, client, make_account, data_dir):
    for name in ("products.json", "carts.json", "orders.json"):
        (data_dir / name).write_text("[]", encoding="utf-8")
    product = client.post("/restaurants/101/menu", json={"name": "Taco", "category": "Main", "price": 5.0})
    product_id = product.json()["product_id"]
    for quantity in (2, 3):
        customer_id, headers = make_account("customer")
        assert client.post(f"/customers/{customer_id}/cart", headers=headers).status_code in (200, 201)
        added = client.post(f"/customers/{customer_id}/cart/items", headers=headers,
                            json={"product_id": product_id, "quantity": quantity})
        assert added.status_code == 200
        assert client.post(f"/customers/{customer_id}/checkout", headers=headers).status_code == 201

    assert admin.get(TOP_ITEMS).json() == [
        {"product_id": product_id, "name": "Taco", "quantity": 5, "order_count": 2},
    ]


@pytest.mark.parametrize("limit", ["0", "101", "-1", "abc", "1.5", ""])
def test_invalid_limit_returns_422(admin, place_order, data_dir, limit):
    place_order()
    before = storage_bytes(data_dir)
    response = admin.get(f"{TOP_ITEMS}?limit={limit}")
    assert response.status_code == 422 and isinstance(response.json()["detail"], list)
    assert storage_bytes(data_dir) == before


@pytest.mark.parametrize("limit", [1, 100])
def test_limit_bounds_are_accepted(admin, place_order, limit):
    place_order(items=(("A", 1.0, 1), ("B", 1.0, 2)))
    assert len(admin.get(TOP_ITEMS, params={"limit": limit}).json()) == min(limit, 2)


def test_default_limit_is_ten(admin, place_order):
    place_order(items=tuple((f"Item {index}", 1.0, index) for index in range(1, 13)))
    rows = admin.get(TOP_ITEMS).json()
    assert [row["quantity"] for row in rows] == list(range(12, 2, -1))


@pytest.mark.parametrize("role,active,expected", [
    (None, True, 401), ("customer", True, 403), ("restaurant_owner", True, 403),
    ("driver", True, 403), ("admin", False, 403),
])
def test_only_active_admins_read_reports(
    anonymous_client, make_account, place_order, data_dir, role, active, expected,
):
    place_order()
    headers = {} if role is None else make_account(role, active=active)[1]
    before = storage_bytes(data_dir)
    for path in PATHS:
        # Guards run before query validation.
        url = f"{path}?limit=abc" if path == TOP_ITEMS else path
        response = anonymous_client.get(url, headers=headers)
        assert response.status_code == expected
        assert response.json() == {"detail": "Invalid credentials" if expected == 401 else "Forbidden"}
    assert storage_bytes(data_dir) == before


@pytest.mark.parametrize("content", [None, "{broken", "{}", '[{"order_id":1}]'])
def test_bad_storage_is_500_and_left_untouched(make_account, place_order, data_dir, content):
    place_order()
    _, headers = make_account("admin")
    path = data_dir / "orders.json"
    if content is None:
        path.unlink()
    else:
        path.write_text(content, encoding="utf-8")
    before = storage_bytes(data_dir)
    with TestClient(app, headers=headers, raise_server_exceptions=False) as http:
        for url in PATHS:
            response = http.get(url)
            assert response.status_code == 500 and response.text == "Internal Server Error"
    assert storage_bytes(data_dir) == before


def test_openapi_contract(admin, data_dir):
    spec = admin.get("/openapi.json").json()
    for path in PATHS:
        operation = spec["paths"][path]["get"]
        assert operation["summary"] and operation["description"]
        assert operation["tags"] == ["Reports"]
        assert operation["security"] == [{"HTTPBearer": []}]
        expected = {"200", "401", "403", "500"} | ({"422"} if path == TOP_ITEMS else set())
        assert set(operation["responses"]) == expected
        for parameter in operation.get("parameters", []):
            assert parameter["description"] and parameter["schema"]["examples"]
        example = operation["responses"]["200"]["content"]["application/json"]["example"]
        assert isinstance(example, list) and example
        for row in example:
            MODELS[path].model_validate(row, strict=True)
        assert "text/plain" in operation["responses"]["500"]["content"]
    validation = spec["paths"][TOP_ITEMS]["get"]["responses"]["422"]
    assert validation["description"].startswith("limit is not an integer")
    assert validation["content"]["application/json"]["schema"]["$ref"].endswith("/HTTPValidationError")
    limit = spec["paths"][TOP_ITEMS]["get"]["parameters"][0]
    assert limit["name"] == "limit" and limit["schema"]["minimum"] == 1
    assert limit["schema"]["maximum"] == 100 and limit["schema"]["default"] == 10
