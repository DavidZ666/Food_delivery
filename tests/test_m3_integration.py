"""M3 end-to-end scenarios, role matrix and persistence failures (#165).

Every request goes through the real routes, services and repositories against a
temporary data folder (the ``data_dir`` fixture), so committed data/ files are
never touched. Accounts are written straight to the repository with one shared
password hash so the role matrix does not pay for scrypt on every case.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import NamedTuple
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core import customer_auth
from app.main import app
from app.repositories import customer_repo, json_store


PASSWORD = "m3-integration-password"
PASSWORD_HASH = customer_auth.hash_password(PASSWORD)
OLD_ADDRESS = {"address": "1 Main St", "city": "Kelowna", "province": "BC", "postal_code": "V1V 1V1"}
NEW_ADDRESS = {"address": "77 Lakeshore Rd", "city": "Kelowna", "province": "BC", "postal_code": "V1W 2X3"}
ALL_STATUSES = ("placed", "preparing", "ready_for_pickup", "out_for_delivery", "delivered", "cancelled")
REVENUE = "/reports/revenue-by-restaurant"
TOP_ITEMS = "/reports/top-menu-items"
STATUS_COUNTS = "/reports/order-status-counts"


class Account(NamedTuple):
    id: int
    headers: dict
    email: str


def account(role, *, active=True, name=None):
    """Store an account with the given role and issue it a bearer token."""
    email = f"m3-it-{uuid4().hex}@example.com"
    record = customer_repo.create({
        "name": name or f"M3 {role.replace('_', ' ').title()}", "email": email, "phone": "250-555-0100",
        "delivery_address": OLD_ADDRESS, "password_hash": PASSWORD_HASH, "role": role, "is_active": active,
    })
    return Account(record["id"], {"Authorization": f"Bearer {customer_auth.issue_token(record['id'])}"}, email)


def storage_bytes(data_dir):
    """Every file in the data folder, so stray temporary files also count as a change."""
    return {path.name: path.read_bytes() for path in sorted(data_dir.iterdir())}


def status_counts(http, headers):
    response = http.get(STATUS_COUNTS, headers=headers)
    assert response.status_code == 200, response.text
    return {row["status"]: row["count"] for row in response.json()}


def counts(**nonzero):
    return {status: nonzero.get(status, 0) for status in ALL_STATUSES}


class Shop:
    """Drive the API as the restaurant owner, an admin, a driver and one customer."""

    def __init__(self, http, manager_headers, customer=None):
        self.http = http
        self.manager = manager_headers
        self.admin = account("admin", name="Ada Admin")
        self.driver = account("driver", name="Dana Driver")
        self.customer = customer or account("customer", name="Casey Customer")

    def ok(self, response, expected=200):
        assert response.status_code == expected, response.text
        return response.json()

    def add_menu_item(self, name, price, restaurant_id=101):
        return self.ok(self.http.post(f"/restaurants/{restaurant_id}/menu", headers=self.manager,
                                      json={"name": name, "category": "Main", "price": price}), 201)["product_id"]

    def fill_cart(self, *lines):
        """Create the cart if needed and add (product_id, quantity) lines."""
        path = f"/customers/{self.customer.id}/cart"
        response = self.http.post(path, headers=self.customer.headers)
        assert response.status_code in (200, 201), response.text
        for product_id, quantity in lines:
            self.ok(self.http.post(f"{path}/items", headers=self.customer.headers,
                                   json={"product_id": product_id, "quantity": quantity}))
        return self.cart()

    def cart(self):
        return self.ok(self.http.get(f"/customers/{self.customer.id}/cart", headers=self.customer.headers))

    def checkout(self, expected=201):
        response = self.http.post(f"/customers/{self.customer.id}/checkout", headers=self.customer.headers)
        assert response.status_code == expected, response.text
        return response.json()

    def history(self):
        return self.ok(self.http.get(f"/customers/{self.customer.id}/orders", headers=self.customer.headers))

    def customer_order(self, order_id):
        return self.ok(self.http.get(f"/customers/{self.customer.id}/orders/{order_id}",
                                     headers=self.customer.headers))

    def management_order(self, order_id):
        return self.ok(self.http.get(f"/orders/{order_id}", headers=self.manager))

    def advance(self, order_id, target):
        return self.http.post(f"/orders/{order_id}/status", headers=self.manager, json={"status": target})

    def make_ready(self, order_id):
        for target in ("preparing", "ready_for_pickup"):
            self.ok(self.advance(order_id, target))

    def create_delivery(self, order_id):
        return self.http.post(f"/orders/{order_id}/deliveries", headers=self.admin.headers)

    def assign(self, delivery_id, driver_id=None):
        return self.http.put(f"/deliveries/{delivery_id}/driver", headers=self.admin.headers,
                             json={"driver_id": driver_id or self.driver.id})

    def step(self, delivery_id, target, headers=None):
        return self.http.post(f"/deliveries/{delivery_id}/status", headers=headers or self.driver.headers,
                              json={"status": target})

    def delivery(self, delivery_id):
        return self.ok(self.http.get(f"/deliveries/{delivery_id}", headers=self.admin.headers))


@pytest.fixture
def store(data_dir):
    for name in ("products.json", "carts.json", "orders.json"):
        (data_dir / name).write_text("[]", encoding="utf-8")
    return data_dir


@pytest.fixture
def http(store):
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client


@pytest.fixture
def shop(http, manager_headers):
    return Shop(http, manager_headers)


# --------------------------------------------------------------------------- #
# The five end-to-end scenarios from the M3 specification (section 5)
# --------------------------------------------------------------------------- #

RESTART_SCRIPT = """
import json, sys
from fastapi.testclient import TestClient
from app.main import app
with TestClient(app) as client:
    def login(email):
        body = client.post('/auth/login', json={'email': email, 'password': sys.argv[3]}).json()
        return body['customer']['id'], {'Authorization': 'Bearer ' + body['access_token']}
    _, admin = login(sys.argv[1])
    customer_id, customer = login(sys.argv[2])
    reports = [client.get(path, headers=admin).json() for path in
               ('/reports/revenue-by-restaurant', '/reports/top-menu-items', '/reports/order-status-counts')]
    history = client.get(f'/customers/{customer_id}/orders', headers=customer).json()
    print(json.dumps({'reports': reports, 'history': history}))
"""


def test_standard_fulfillment_reaches_reports(http, shop, store):
    # The customer registers and signs in through the public API.
    registered = http.post("/customers", json={
        "name": "Casey Customer", "email": "casey@example.com", "password": PASSWORD,
        "phone": "250-555-0101", "delivery_address": OLD_ADDRESS,
    })
    assert registered.status_code == 201, registered.text
    login = shop.ok(http.post("/auth/login", json={"email": "casey@example.com", "password": PASSWORD}))
    shop.customer = Account(login["customer"]["id"],
                            {"Authorization": f"Bearer {login['access_token']}"}, "casey@example.com")

    taco = shop.add_menu_item("Taco", 4.5)
    churro = shop.add_menu_item("Churro", 2.25)
    menu = shop.ok(http.get("/restaurants/101/menu"))
    assert [(item["name"], item["price"]) for item in menu] == [("Taco", 4.5), ("Churro", 2.25)]

    # cart -> checkout
    cart = shop.fill_cart((taco, 2), (churro, 1))
    assert cart["total"] == 11.25
    order = shop.checkout()
    order_id = order["order_id"]
    assert (order["status"], order["total"], order["restaurant_name"]) == ("placed", 11.25, "Testaurant")
    assert shop.cart()["items"] == []
    # A second order stays in progress, so the reports must tell the two apart.
    shop.fill_cart((churro, 4))
    pending_order = shop.checkout()

    # order progression -> delivery dispatch
    shop.make_ready(order_id)
    delivery = shop.ok(shop.create_delivery(order_id), 201)
    assert (delivery["status"], delivery["driver_id"]) == ("pending", None)
    assert delivery["delivery_address"] == OLD_ADDRESS and delivery["restaurant_name"] == "Testaurant"
    drivers = shop.ok(http.get("/drivers", headers=shop.admin.headers))
    assert {"id": shop.driver.id, "name": "Dana Driver", "phone": "250-555-0100"} in drivers
    shop.ok(shop.assign(delivery["delivery_id"]))
    mine = shop.ok(http.get("/drivers/me/deliveries", headers=shop.driver.headers))
    assert [d["delivery_id"] for d in mine] == [delivery["delivery_id"]]

    # pickup and completion move the order in the same write
    assert shop.ok(shop.step(delivery["delivery_id"], "picked_up"))["status"] == "picked_up"
    assert shop.management_order(order_id)["status"] == "out_for_delivery"
    assert shop.ok(shop.step(delivery["delivery_id"], "delivered"))["status"] == "delivered"

    delivered = shop.customer_order(order_id)
    assert delivered["status"] == "delivered"
    assert [entry["status"] for entry in delivered["status_history"]] == [
        "placed", "preparing", "ready_for_pickup", "out_for_delivery", "delivered"]
    assert delivered["delivery"] == {
        "delivery_id": delivery["delivery_id"], "status": "delivered", "driver_name": "Dana Driver"}
    assert (delivered["items"], delivered["total"]) == (order["items"], order["total"])

    # Restart: a fresh process signs in again and reads the persisted reports.
    result = subprocess.run(
        [sys.executable, "-c", RESTART_SCRIPT, shop.admin.email, shop.customer.email, PASSWORD],
        cwd=Path(__file__).resolve().parents[1],
        env={**os.environ, "FOOD_DELIVERY_DATA_DIR": str(store)},
        capture_output=True, text=True, encoding="utf-8", timeout=30,
    )
    assert result.returncode == 0, result.stderr
    after_restart = json.loads(result.stdout)
    revenue, top_items, status_rows = after_restart["reports"]
    assert revenue == [{"restaurant_id": 101, "restaurant_name": "Testaurant",
                        "delivered_orders": 1, "revenue": order["total"]}]
    assert top_items == [
        {"product_id": churro, "name": "Churro", "quantity": 5, "order_count": 2},
        {"product_id": taco, "name": "Taco", "quantity": 2, "order_count": 1},
    ]
    assert {row["status"]: row["count"] for row in status_rows} == counts(placed=1, delivered=1)
    assert [(o["order_id"], o["status"]) for o in after_restart["history"]] == [
        (order_id, "delivered"), (pending_order["order_id"], "placed")]


def test_unavailable_item_blocks_checkout_without_partial_order(http, shop, store):
    taco = shop.add_menu_item("Taco", 5.0)
    soda = shop.add_menu_item("Soda", 1.5)
    shop.fill_cart((taco, 2), (soda, 1))

    # The owner marks the soda unavailable after it is already in the cart.
    patched = shop.ok(http.patch(f"/restaurants/101/menu/{soda}", headers=shop.manager,
                                 json={"is_available": False}))
    assert patched["is_available"] is False
    cart_before = shop.cart()
    orders_before = (store / "orders.json").read_bytes()

    rejected = shop.checkout(expected=409)
    assert rejected == {"detail": "Menu item is unavailable"}
    assert (store / "orders.json").read_bytes() == orders_before
    assert shop.history() == []
    assert shop.ok(http.get("/orders", headers=shop.manager)) == []
    assert shop.cart() == cart_before  # nothing consumed
    assert status_counts(http, shop.admin.headers) == counts()

    # Removing the unavailable item lets the remaining cart check out on its own.
    shop.ok(http.delete(f"/customers/{shop.customer.id}/cart/items/{soda}", headers=shop.customer.headers))
    order = shop.checkout()
    assert [(i["product_id"], i["quantity"]) for i in order["items"]] == [(taco, 2)]
    assert order["total"] == 10.0
    assert [o["order_id"] for o in shop.history()] == [order["order_id"]]


def test_price_change_before_checkout_uses_current_price(http, shop):
    taco = shop.add_menu_item("Taco", 5.0)
    shop.fill_cart((taco, 2))
    first = shop.checkout()
    assert (first["items"][0]["unit_price"], first["total"]) == (5.0, 10.0)

    # A new cart is built at the old price, then the owner raises it before checkout.
    shop.fill_cart((taco, 3))
    shop.ok(http.patch(f"/restaurants/101/menu/{taco}", headers=shop.manager, json={"price": 6.5}))
    assert shop.ok(http.get("/restaurants/101/menu"))[0]["price"] == 6.5

    second = shop.checkout()
    assert [(i["unit_price"], i["quantity"], i["line_total"]) for i in second["items"]] == [(6.5, 3, 19.5)]
    assert second["subtotal"] == second["total"] == 19.5

    # The earlier order keeps the price it was bought at, for the customer and management.
    assert shop.customer_order(first["order_id"]) == first
    stored_first = shop.management_order(first["order_id"])
    assert (stored_first["items"], stored_first["total"]) == (first["items"], 10.0)
    assert [o["total"] for o in shop.history()] == [10.0, 19.5]


def test_address_change_keeps_historical_address(http, shop):
    taco = shop.add_menu_item("Taco", 5.0)
    shop.fill_cart((taco, 1))
    first = shop.checkout()
    assert first["delivery_address"] == OLD_ADDRESS

    profile = shop.ok(http.patch(f"/customers/{shop.customer.id}", headers=shop.customer.headers,
                                 json={"delivery_address": NEW_ADDRESS}))
    assert profile["delivery_address"] == NEW_ADDRESS

    shop.fill_cart((taco, 1))
    second = shop.checkout()
    assert second["delivery_address"] == NEW_ADDRESS
    assert shop.customer_order(first["order_id"])["delivery_address"] == OLD_ADDRESS
    assert shop.management_order(first["order_id"])["delivery_address"] == OLD_ADDRESS

    # A delivery dispatched after the change still goes to the address captured at checkout.
    shop.make_ready(first["order_id"])
    delivery = shop.ok(shop.create_delivery(first["order_id"]), 201)
    assert delivery["delivery_address"] == OLD_ADDRESS
    shop.make_ready(second["order_id"])
    assert shop.ok(shop.create_delivery(second["order_id"]), 201)["delivery_address"] == NEW_ADDRESS


def test_cancellation_and_invalid_transitions(http, shop, store):
    taco = shop.add_menu_item("Taco", 5.0)
    orders = []
    for _ in range(4):
        shop.fill_cart((taco, 1))
        orders.append(shop.checkout()["order_id"])
    by_customer, by_management, skipped, ready = orders
    customer_cancel = f"/customers/{shop.customer.id}/orders/{{}}/cancel"

    def conflict(response, detail):
        assert response.status_code == 409, response.text
        assert response.json() == {"detail": detail}

    # The customer cancels their own placed order; repeating it or progressing it is rejected.
    cancelled = shop.ok(http.post(customer_cancel.format(by_customer), headers=shop.customer.headers))
    assert cancelled["status"] == "cancelled"
    before = storage_bytes(store)
    conflict(http.post(customer_cancel.format(by_customer), headers=shop.customer.headers),
             "Cannot change order status from cancelled to cancelled")
    conflict(shop.advance(by_customer, "preparing"), "Cannot change order status from cancelled to preparing")
    conflict(http.post(f"/orders/{by_customer}/cancel", headers=shop.manager),
             "Cannot change order status from cancelled to cancelled")
    assert storage_bytes(store) == before

    # Once preparing, only management may cancel.
    shop.ok(shop.advance(by_management, "preparing"))
    conflict(http.post(customer_cancel.format(by_management), headers=shop.customer.headers),
             "Cannot change order status from preparing to cancelled")
    assert shop.ok(http.post(f"/orders/{by_management}/cancel", headers=shop.manager))["status"] == "cancelled"

    # Skipped steps and statuses this route never sets are rejected without writing.
    before = storage_bytes(store)
    conflict(shop.advance(skipped, "ready_for_pickup"), "Cannot change order status from placed to ready_for_pickup")
    conflict(shop.create_delivery(skipped), "Order is not ready for pickup")
    assert shop.advance(skipped, "delivered").status_code == 422
    assert storage_bytes(store) == before

    # A ready order can no longer be cancelled, and delivery steps cannot be skipped.
    shop.make_ready(ready)
    conflict(http.post(f"/orders/{ready}/cancel", headers=shop.manager),
             "Cannot change order status from ready_for_pickup to cancelled")
    delivery_id = shop.ok(shop.create_delivery(ready), 201)["delivery_id"]
    conflict(shop.step(delivery_id, "picked_up", shop.admin.headers),
             "Cannot change delivery status from pending to picked_up")
    shop.ok(shop.assign(delivery_id))
    conflict(shop.step(delivery_id, "delivered"), "Cannot change delivery status from assigned to delivered")
    assert shop.management_order(ready)["status"] == "ready_for_pickup"

    # Cancelled orders stay retrievable and never count as revenue.
    history = {o["order_id"]: o["status"] for o in shop.history()}
    assert history == {by_customer: "cancelled", by_management: "cancelled",
                       skipped: "placed", ready: "ready_for_pickup"}
    cancelled_rows = shop.ok(http.get("/orders", headers=shop.manager, params={"status": "cancelled"}))
    assert [o["order_id"] for o in cancelled_rows] == [by_customer, by_management]
    assert shop.ok(http.get(REVENUE, headers=shop.admin.headers)) == []
    assert status_counts(http, shop.admin.headers) == counts(placed=1, ready_for_pickup=1, cancelled=2)


# --------------------------------------------------------------------------- #
# Role matrix over every M3 route and the customer-owned routes
# --------------------------------------------------------------------------- #

MANAGEMENT = {"restaurant_owner", "admin"}
ADMIN = {"admin"}
ASSIGNED_DRIVER_OR_ADMIN = {"driver", "admin"}
ANY_DRIVER = {"driver", "other_driver"}
CUSTOMER_OWNER = {"customer"}
ACCOUNT_OR_ADMIN = {"customer", "admin"}
PRINCIPALS = ["anonymous", "customer", "other_customer", "restaurant_owner", "admin",
              "driver", "other_driver", "deactivated_admin"]

# (method, path template, well-formed body, principals allowed past the guards).
# Paths are the registered templates. {customer_id} owns {order_id} (placed) and a
# ready order whose delivery {delivery_id} is assigned to "driver"; READY_ORDER_ROUTES
# use the ready order as {order_id}. Every body is valid so that a 422 can never
# mask the guard result.
M3_ROUTES = [
    # Management order reads, progression and cancellation (#143, #144)
    ("GET", "/orders", None, MANAGEMENT),
    ("GET", "/orders/{order_id}", None, MANAGEMENT),
    ("POST", "/orders/{order_id}/status", {"status": "preparing"}, MANAGEMENT),
    ("POST", "/orders/{order_id}/cancel", None, MANAGEMENT),
    # Deliveries and drivers (#151, #153)
    ("POST", "/orders/{order_id}/deliveries", None, ADMIN),
    ("GET", "/deliveries", None, ADMIN),
    ("GET", "/deliveries/{delivery_id}", None, ASSIGNED_DRIVER_OR_ADMIN),
    ("PUT", "/deliveries/{delivery_id}/driver", {"driver_id": "{driver_id}"}, ADMIN),
    ("POST", "/deliveries/{delivery_id}/status", {"status": "picked_up"}, ASSIGNED_DRIVER_OR_ADMIN),
    ("POST", "/deliveries/{delivery_id}/cancel", None, ADMIN),
    ("GET", "/drivers", None, ADMIN),
    ("GET", "/drivers/me/deliveries", None, ANY_DRIVER),
    # Reports (#157)
    ("GET", REVENUE, None, ADMIN),
    ("GET", TOP_ITEMS, None, ADMIN),
    ("GET", STATUS_COUNTS, None, ADMIN),
    # Customer orders and cancellation
    ("POST", "/customers/{customer_id}/checkout", None, CUSTOMER_OWNER),
    ("GET", "/customers/{customer_id}/orders", None, ACCOUNT_OR_ADMIN),
    ("GET", "/customers/{customer_id}/orders/{order_id}", None, ACCOUNT_OR_ADMIN),
    ("POST", "/customers/{customer_id}/orders/{order_id}/cancel", None, CUSTOMER_OWNER),
    # Customer cart
    ("GET", "/customers/{customer_id}/cart", None, CUSTOMER_OWNER),
    ("POST", "/customers/{customer_id}/cart", None, CUSTOMER_OWNER),
    ("POST", "/customers/{customer_id}/cart/items", {"product_id": "{product_id}", "quantity": 1}, CUSTOMER_OWNER),
    ("PATCH", "/customers/{customer_id}/cart/items/{product_id}", {"quantity": 2}, CUSTOMER_OWNER),
    ("DELETE", "/customers/{customer_id}/cart/items/{product_id}", None, CUSTOMER_OWNER),
    ("DELETE", "/customers/{customer_id}/cart/items", None, CUSTOMER_OWNER),
    # Customer account
    ("GET", "/customers/{customer_id}", None, ACCOUNT_OR_ADMIN),
    ("PATCH", "/customers/{customer_id}", {"phone": "250-555-0199"}, ACCOUNT_OR_ADMIN),
    ("POST", "/customers/{customer_id}/deactivate", None, ACCOUNT_OR_ADMIN),
]
GUARDED_PREFIXES = ("/orders", "/deliveries", "/drivers", "/reports", "/customers")
PUBLIC_ROUTES = {("POST", "/customers")}  # registration
READY_ORDER_ROUTES = {("POST", "/orders/{order_id}/deliveries")}


def _fill(value, ids):
    """Resolve "{name}" placeholders; a body value that is only a placeholder becomes an int ID."""
    if isinstance(value, dict):
        return {key: _fill(item, ids) for key, item in value.items()}
    if isinstance(value, str) and value.startswith("{") and value.endswith("}"):
        return ids[value[1:-1]]
    return value


@pytest.fixture
def world(http, manager_headers):
    """A placed order, a ready order with an assigned delivery, and one token per principal."""
    shop = Shop(http, manager_headers)
    taco = shop.add_menu_item("Taco", 5.0)
    shop.fill_cart((taco, 1))
    placed = shop.checkout()["order_id"]
    shop.fill_cart((taco, 2))
    ready = shop.checkout()["order_id"]
    shop.make_ready(ready)
    delivery_id = shop.ok(shop.create_delivery(ready), 201)["delivery_id"]
    shop.ok(shop.assign(delivery_id))
    shop.fill_cart((taco, 1))  # leave a non-empty cart for the cart routes
    headers = {
        "anonymous": {}, "customer": shop.customer.headers,
        "other_customer": account("customer").headers, "restaurant_owner": manager_headers,
        "admin": shop.admin.headers, "driver": shop.driver.headers,
        "other_driver": account("driver").headers,
        "deactivated_admin": account("admin", active=False).headers,
    }
    ids = {"customer_id": shop.customer.id, "order_id": placed, "ready_order_id": ready,
           "delivery_id": delivery_id, "driver_id": shop.driver.id, "product_id": taco}
    return headers, ids


def test_role_matrix_covers_every_guarded_route():
    """A new order, delivery, report or customer route must be added to M3_ROUTES."""
    registered = {
        (method.upper(), path)
        for path, operations in app.openapi()["paths"].items() if path.startswith(GUARDED_PREFIXES)
        for method in operations
    } - PUBLIC_ROUTES
    assert registered == {(method, path) for method, path, _body, _allowed in M3_ROUTES}


@pytest.mark.parametrize("principal", PRINCIPALS)
@pytest.mark.parametrize(
    "method,path,body,allowed", M3_ROUTES, ids=[f"{method} {path}" for method, path, *_ in M3_ROUTES],
)
def test_role_matrix(http, store, world, method, path, body, allowed, principal):
    headers, ids = world
    if (method, path) in READY_ORDER_ROUTES:
        ids = {**ids, "order_id": ids["ready_order_id"]}
    before = storage_bytes(store)
    response = http.request(method, path.format(**ids), headers=headers[principal], json=_fill(body, ids))

    if principal in allowed:
        assert response.status_code not in (401, 403), response.text
        assert response.status_code < 500, response.text
    elif principal == "anonymous":
        assert response.status_code == 401
        assert response.json() == {"detail": "Invalid credentials"}
        assert response.headers["www-authenticate"] == "Bearer"
        assert storage_bytes(store) == before
    else:
        assert response.status_code == 403, response.text
        assert response.json() == {"detail": "Forbidden"}
        assert storage_bytes(store) == before


# --------------------------------------------------------------------------- #
# Persistence failures in multi-step workflows
# --------------------------------------------------------------------------- #

STAGES = ("cart", "placed", "ready", "pending", "assigned", "picked_up")


def stage_shop(shop, stage):
    """Bring one order (and its delivery) to stage through the API; returns (order_id, delivery_id)."""
    taco = shop.add_menu_item("Taco", 5.0)
    soda = shop.add_menu_item("Soda", 1.25)
    shop.fill_cart((taco, 2), (soda, 1))
    order_id = delivery_id = None
    reached = STAGES.index(stage)
    if reached >= STAGES.index("placed"):
        order_id = shop.checkout()["order_id"]
    if reached >= STAGES.index("ready"):
        shop.make_ready(order_id)
    if reached >= STAGES.index("pending"):
        delivery_id = shop.ok(shop.create_delivery(order_id), 201)["delivery_id"]
    if reached >= STAGES.index("assigned"):
        shop.ok(shop.assign(delivery_id))
    if reached >= STAGES.index("picked_up"):
        shop.ok(shop.step(delivery_id, "picked_up"))
    return order_id, delivery_id


# workflow: (starting stage, actor, method, path, body, success code,
#            (order status, delivery status) after a successful retry)
WORKFLOWS = {
    "checkout": ("cart", "customer", "POST", "/customers/{customer_id}/checkout", None, 201, ("placed", None)),
    "customer_cancel": ("placed", "customer", "POST", "/customers/{customer_id}/orders/{order_id}/cancel",
                        None, 200, ("cancelled", None)),
    "management_progression": ("placed", "manager", "POST", "/orders/{order_id}/status",
                               {"status": "preparing"}, 200, ("preparing", None)),
    "management_cancel": ("placed", "manager", "POST", "/orders/{order_id}/cancel", None, 200,
                          ("cancelled", None)),
    "delivery_creation": ("ready", "admin", "POST", "/orders/{order_id}/deliveries", None, 201,
                          ("ready_for_pickup", "pending")),
    "driver_assignment": ("pending", "admin", "PUT", "/deliveries/{delivery_id}/driver",
                          {"driver_id": "{driver_id}"}, 200, ("ready_for_pickup", "assigned")),
    "delivery_pickup": ("assigned", "driver", "POST", "/deliveries/{delivery_id}/status",
                        {"status": "picked_up"}, 200, ("out_for_delivery", "picked_up")),
    "delivery_completion": ("picked_up", "driver", "POST", "/deliveries/{delivery_id}/status",
                            {"status": "delivered"}, 200, ("delivered", "delivered")),
    "delivery_cancellation": ("assigned", "admin", "POST", "/deliveries/{delivery_id}/cancel", None, 200,
                              ("ready_for_pickup", "cancelled")),
}
STAGE_STATE = {
    "cart": (None, None), "placed": ("placed", None), "ready": ("ready_for_pickup", None),
    "pending": ("ready_for_pickup", "pending"), "assigned": ("ready_for_pickup", "assigned"),
    "picked_up": ("out_for_delivery", "picked_up"),
}


def observed_state(shop, order_id, delivery_id):
    """(order status, delivery status) as the API reports them; None where absent."""
    if order_id is None:
        orders = shop.history()
        if not orders:
            return None, None
        order_id = orders[-1]["order_id"]
    order = shop.management_order(order_id)
    delivery = order["delivery"]
    if delivery_id is None and delivery is None:
        return order["status"], None
    delivery = shop.delivery(delivery_id or delivery["delivery_id"])
    return order["status"], delivery["status"]


@pytest.mark.parametrize("workflow", WORKFLOWS)
def test_orders_file_write_failure_leaves_no_partial_state(http, shop, store, monkeypatch, workflow):
    stage, actor, method, path, body, success, after = WORKFLOWS[workflow]
    order_id, delivery_id = stage_shop(shop, stage)
    ids = {"customer_id": shop.customer.id, "order_id": order_id, "delivery_id": delivery_id,
           "driver_id": shop.driver.id}
    headers = {"customer": shop.customer.headers, "manager": shop.manager,
               "admin": shop.admin.headers, "driver": shop.driver.headers}[actor]
    url, payload = path.format(**ids), _fill(body, ids)
    cart_before = shop.cart()
    before = storage_bytes(store)
    real_replace = json_store.os.replace
    attempts = []

    def fail_orders_file(source, destination):
        if Path(destination).name == "orders.json":
            attempts.append(destination)
            raise OSError("injected orders.json write failure")
        return real_replace(source, destination)

    with monkeypatch.context() as patch:
        patch.setattr(json_store.os, "replace", fail_orders_file)
        response = http.request(method, url, headers=headers, json=payload)

    # An API error, no partial write and no leftover temporary file.
    assert attempts, "the workflow never tried to write orders.json"
    assert response.status_code == 500 and response.text == "Internal Server Error"
    assert storage_bytes(store) == before
    assert observed_state(shop, order_id, delivery_id) == STAGE_STATE[stage]
    assert shop.cart() == cart_before
    if workflow == "checkout":
        assert cart_before["items"] and shop.history() == []  # the cart was not cleared
    assert shop.ok(http.get(REVENUE, headers=shop.admin.headers)) == []  # nothing counts as delivered

    # Once storage recovers, the same request succeeds exactly once.
    retried = http.request(method, url, headers=headers, json=payload)
    assert retried.status_code == success, retried.text
    assert observed_state(shop, order_id, delivery_id) == after
    if workflow == "checkout":
        assert shop.cart()["items"] == []
        assert len(shop.history()) == 1  # the failed attempt left no order behind
        assert [(i["quantity"], i["line_total"]) for i in retried.json()["items"]] == [(2, 10.0), (1, 1.25)]
    if workflow == "delivery_completion":
        assert shop.ok(http.get(REVENUE, headers=shop.admin.headers)) == [
            {"restaurant_id": 101, "restaurant_name": "Testaurant", "delivered_orders": 1, "revenue": 11.25}]


# --------------------------------------------------------------------------- #
# Regression tests for defects found during M3 review
# --------------------------------------------------------------------------- #

def test_regression_149_delivery_ids_are_never_reused_across_orders(http, shop, store):
    """#149: a cancelled delivery is kept, so new deliveries get fresh IDs on any order."""
    taco = shop.add_menu_item("Taco", 5.0)
    order_ids = []
    for _ in range(2):
        shop.fill_cart((taco, 1))
        order_ids.append(shop.checkout()["order_id"])
        shop.make_ready(order_ids[-1])
    first, second = order_ids

    cancelled = shop.ok(shop.create_delivery(first), 201)["delivery_id"]
    shop.ok(http.post(f"/deliveries/{cancelled}/cancel", headers=shop.admin.headers))
    replacement = shop.ok(shop.create_delivery(first), 201)["delivery_id"]
    other = shop.ok(shop.create_delivery(second), 201)["delivery_id"]

    assert len({cancelled, replacement, other}) == 3
    listed = shop.ok(http.get("/deliveries", headers=shop.admin.headers))
    assert [(d["delivery_id"], d["order_id"], d["status"]) for d in listed] == sorted([
        (cancelled, first, "cancelled"), (replacement, first, "pending"), (other, second, "pending")])
    assert shop.delivery(cancelled)["status"] == "cancelled"
    assert shop.customer_order(first)["delivery"]["delivery_id"] == replacement
