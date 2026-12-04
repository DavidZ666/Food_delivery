"""Delivery dispatch API (#151): creation, reads, driver list and assignment over real checkout data."""
import json

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.repositories import json_store, order_repo
from app.schemas.delivery import Delivery, DriverRead
from app.services.order_lifecycle import transition_order
from tests.test_delivery_storage import assign, cancel, complete, pickup


OPERATIONS = [
    ("post", "/orders/{order_id}/deliveries", None),
    ("get", "/deliveries", None),
    ("get", "/deliveries/{delivery_id}", None),
    ("put", "/deliveries/{delivery_id}/driver", {"driver_id": 1}),
    ("get", "/drivers", None),
    ("get", "/drivers/me/deliveries", None),
]
ADMIN_ONLY = [operation for operation in OPERATIONS
              if operation[1] not in {"/deliveries/{delivery_id}", "/drivers/me/deliveries"}]


@pytest.fixture
def admin(make_account):
    return make_account("admin")


@pytest.fixture
def ready_order(client, place_order):
    """Place an order and advance it to ready_for_pickup through the management API."""
    def make(**kwargs):
        order = place_order(**kwargs)
        for target in ("preparing", "ready_for_pickup"):
            response = client.post(f"/orders/{order['order_id']}/status", json={"status": target})
            assert response.status_code == 200, response.text
        return response.json()

    return make


def create(client, admin, order_id):
    return client.post(f"/orders/{order_id}/deliveries", headers=admin[1])


def assign_driver(client, admin, delivery_id, driver_id):
    return client.put(f"/deliveries/{delivery_id}/driver", headers=admin[1], json={"driver_id": driver_id})


def snapshot(data_dir):
    return {path.name: path.read_bytes() for path in data_dir.iterdir()}


def statuses(history):
    return [entry["status"] for entry in history]


def test_create_returns_pending_delivery_from_order_snapshot(client, admin, ready_order, data_dir):
    order = ready_order()

    response = create(client, admin, order["order_id"])

    assert response.status_code == 201
    delivery = response.json()
    Delivery.model_validate(delivery, strict=True)
    assert delivery == {
        "delivery_id": 1, "order_id": order["order_id"], "restaurant_id": 101,
        "restaurant_name": "Testaurant", "delivery_address": order["delivery_address"],
        "driver_id": None, "driver_name": None, "status": "pending",
        "status_history": delivery["status_history"],
    }
    assert statuses(delivery["status_history"]) == ["pending"]
    # Dispatch does not move the order; pickup (#153) does.
    stored = client.get(f"/orders/{order['order_id']}", headers=admin[1]).json()
    assert stored["status"] == "ready_for_pickup"
    assert stored["status_history"] == order["status_history"]
    assert stored["delivery"] == {"delivery_id": 1, "status": "pending", "driver_name": None}
    assert client.get("/deliveries/1", headers=admin[1]).json() == delivery


@pytest.mark.parametrize("status", ["placed", "preparing", "cancelled", "out_for_delivery", "delivered"])
def test_create_rejects_orders_that_are_not_ready(client, admin, place_order, data_dir, status):
    order_id = place_order()["order_id"]
    if status == "cancelled":
        transition_order(order_id, "cancelled", "customer")
    elif status != "placed":
        transition_order(order_id, "preparing", "management")
    if status in {"out_for_delivery", "delivered"}:
        transition_order(order_id, "ready_for_pickup", "management")
        _, created = order_repo.create_delivery(order_id, lambda record: None)
        for change in (assign, pickup, complete)[:2 if status == "out_for_delivery" else 3]:
            order_repo.update_delivery(created["delivery_id"], change)
    before = snapshot(data_dir)

    response = create(client, admin, order_id)

    assert response.status_code == 409
    assert response.json() == {"detail": "Order is not ready for pickup"}
    assert snapshot(data_dir) == before


@pytest.mark.parametrize("existing", ["pending", "assigned"])
def test_create_rejects_a_second_active_delivery(client, admin, make_account, ready_order, data_dir, existing):
    order_id = ready_order()["order_id"]
    assert create(client, admin, order_id).status_code == 201
    if existing == "assigned":
        assert assign_driver(client, admin, 1, make_account("driver")[0]).status_code == 200
    before = snapshot(data_dir)

    response = create(client, admin, order_id)

    assert response.status_code == 409
    assert response.json() == {"detail": "Order already has an active delivery"}
    assert snapshot(data_dir) == before


def test_cancelled_delivery_allows_a_new_one_with_a_fresh_id(client, admin, ready_order):
    order_id = ready_order()["order_id"]
    assert create(client, admin, order_id).status_code == 201
    order_repo.update_delivery(1, cancel)

    response = create(client, admin, order_id)

    assert response.status_code == 201
    assert response.json()["delivery_id"] == 2 and response.json()["status"] == "pending"


def test_create_unknown_order_is_404(client, admin, ready_order, data_dir):
    ready_order()
    before = snapshot(data_dir)
    response = create(client, admin, 999)
    assert response.status_code == 404 and response.json() == {"detail": "Order not found"}
    assert snapshot(data_dir) == before


def test_list_sorts_by_delivery_id_and_filters_by_status(client, admin, make_account, ready_order, data_dir):
    first, second, third = (ready_order()["order_id"] for _ in range(3))
    for order_id in (third, first, second):
        assert create(client, admin, order_id).status_code == 201
    assert assign_driver(client, admin, 2, make_account("driver")[0]).status_code == 200
    path = data_dir / "orders.json"
    # Storage order must not accidentally make an unsorted implementation pass.
    path.write_text(json.dumps(list(reversed(json.loads(path.read_text(encoding="utf-8"))))), encoding="utf-8")
    before = path.read_bytes()

    everything = client.get("/deliveries", headers=admin[1])
    assert everything.status_code == 200
    assert [d["delivery_id"] for d in everything.json()] == [1, 2, 3]
    assert [d["order_id"] for d in everything.json()] == [third, first, second]
    for status, expected in [("pending", [1, 3]), ("assigned", [2]), ("picked_up", []), ("cancelled", [])]:
        response = client.get("/deliveries", headers=admin[1], params={"status": status})
        assert response.status_code == 200
        assert [d["delivery_id"] for d in response.json()] == expected
    assert client.get("/deliveries/2", headers=admin[1]).json() == everything.json()[1]
    assert path.read_bytes() == before


def test_list_is_empty_without_deliveries(client, admin, place_order):
    place_order()
    assert client.get("/deliveries", headers=admin[1]).json() == []


@pytest.mark.parametrize("query", ["status=shipped", "status=", "status=PENDING"])
def test_list_rejects_unknown_status(client, admin, ready_order, query):
    ready_order()
    response = client.get(f"/deliveries?{query}", headers=admin[1])
    assert response.status_code == 422 and isinstance(response.json()["detail"], list)


def test_assign_and_reassign_append_history_without_moving_the_order(
    client, admin, make_account, ready_order, data_dir,
):
    order = ready_order()
    assert create(client, admin, order["order_id"]).status_code == 201
    first = make_account("driver", name="Dana Driver")
    second = make_account("driver", name="Sam Second")

    assigned = assign_driver(client, admin, 1, first[0])
    assert assigned.status_code == 200
    body = assigned.json()
    Delivery.model_validate(body, strict=True)
    assert (body["driver_id"], body["driver_name"], body["status"]) == (first[0], "Dana Driver", "assigned")
    assert statuses(body["status_history"]) == ["pending", "assigned"]

    reassigned = assign_driver(client, admin, 1, second[0]).json()
    assert (reassigned["driver_id"], reassigned["driver_name"]) == (second[0], "Sam Second")
    assert statuses(reassigned["status_history"]) == ["pending", "assigned", "assigned"]
    assert reassigned["status_history"][:2] == body["status_history"]

    stored = client.get(f"/orders/{order['order_id']}", headers=admin[1]).json()
    assert stored["status"] == "ready_for_pickup" and stored["status_history"] == order["status_history"]
    assert client.get("/deliveries/1", headers=admin[1]).json() == reassigned
    # The first driver no longer sees it; the second one does.
    assert client.get("/drivers/me/deliveries", headers=first[1]).json() == []
    assert client.get("/drivers/me/deliveries", headers=second[1]).json() == [reassigned]
    assert client.get("/deliveries/1", headers=first[1]).status_code == 403


@pytest.mark.parametrize("account,detail,status_code", [
    ("missing", "Driver not found", 404),
    ("customer", "Account is not an active driver", 409),
    ("restaurant_owner", "Account is not an active driver", 409),
    ("admin", "Account is not an active driver", 409),
    ("inactive_driver", "Account is not an active driver", 409),
])
def test_assign_rejects_accounts_that_are_not_active_drivers(
    client, admin, make_account, ready_order, data_dir, account, detail, status_code,
):
    assert create(client, admin, ready_order()["order_id"]).status_code == 201
    if account == "missing":
        driver_id = 999
    elif account == "inactive_driver":
        driver_id = make_account("driver", active=False)[0]
    else:
        driver_id = make_account(account)[0]
    before = snapshot(data_dir)

    response = assign_driver(client, admin, 1, driver_id)

    assert response.status_code == status_code and response.json() == {"detail": detail}
    assert snapshot(data_dir) == before


def test_assign_unknown_delivery_is_404(client, admin, make_account, ready_order, data_dir):
    assert create(client, admin, ready_order()["order_id"]).status_code == 201
    driver_id = make_account("driver")[0]
    before = snapshot(data_dir)
    response = assign_driver(client, admin, 999, driver_id)
    assert response.status_code == 404 and response.json() == {"detail": "Delivery not found"}
    assert snapshot(data_dir) == before


@pytest.mark.parametrize("progress", [(assign, pickup), (assign, pickup, complete), (cancel,)])
def test_assign_rejects_deliveries_past_assignment(client, admin, make_account, ready_order, data_dir, progress):
    assert create(client, admin, ready_order()["order_id"]).status_code == 201
    for change in progress:
        order_repo.update_delivery(1, change)
    driver_id = make_account("driver")[0]
    before = snapshot(data_dir)

    response = assign_driver(client, admin, 1, driver_id)

    assert response.status_code == 409
    assert response.json() == {"detail": "Delivery can no longer be assigned"}
    assert snapshot(data_dir) == before


@pytest.mark.parametrize("body", [
    {}, {"driver_id": 0}, {"driver_id": -1}, {"driver_id": "abc"}, {"driver_id": None},
    {"driver_id": 1.5}, {"driver_id": 2, "extra": True}, [],
])
def test_assign_rejects_invalid_bodies(client, admin, make_account, ready_order, data_dir, body):
    assert create(client, admin, ready_order()["order_id"]).status_code == 201
    make_account("driver")
    before = snapshot(data_dir)
    response = client.put("/deliveries/1/driver", headers=admin[1], json=body)
    assert response.status_code == 422 and isinstance(response.json()["detail"], list)
    assert snapshot(data_dir) == before


def test_driver_reads_only_their_own_deliveries(client, admin, make_account, ready_order):
    for _ in range(3):
        assert create(client, admin, ready_order()["order_id"]).status_code == 201
    dana = make_account("driver", name="Dana Driver")
    sam = make_account("driver", name="Sam Second")
    idle = make_account("driver")
    for delivery_id, driver in [(3, dana), (1, dana), (2, sam)]:
        assert assign_driver(client, admin, delivery_id, driver[0]).status_code == 200

    mine = client.get("/drivers/me/deliveries", headers=dana[1])
    assert mine.status_code == 200
    assert [d["delivery_id"] for d in mine.json()] == [1, 3]
    assert all(d["driver_id"] == dana[0] for d in mine.json())
    assert client.get("/drivers/me/deliveries", headers=idle[1]).json() == []

    own = client.get("/deliveries/1", headers=dana[1])
    assert own.status_code == 200 and own.json() == mine.json()[0]
    for delivery_id, headers in [(2, dana[1]), (1, sam[1]), (1, idle[1])]:
        response = client.get(f"/deliveries/{delivery_id}", headers=headers)
        assert response.status_code == 403 and response.json() == {"detail": "Forbidden"}


def test_unassigned_delivery_is_hidden_from_drivers(client, admin, make_account, ready_order):
    assert create(client, admin, ready_order()["order_id"]).status_code == 201
    _, headers = make_account("driver")
    assert client.get("/deliveries/1", headers=headers).status_code == 403
    assert client.get("/drivers/me/deliveries", headers=headers).json() == []


@pytest.mark.parametrize("role", ["admin", "driver"])
def test_get_unknown_delivery_is_404(client, make_account, ready_order, role):
    ready_order()
    _, headers = make_account(role)
    response = client.get("/deliveries/999", headers=headers)
    assert response.status_code == 404 and response.json() == {"detail": "Delivery not found"}


def test_drivers_lists_active_drivers_without_private_fields(client, admin, make_account, data_dir):
    zoe = make_account("driver", name="Zoe Driver")
    make_account("driver", active=False)
    make_account("customer")
    make_account("restaurant_owner")
    amy = make_account("driver", name="Amy Driver")
    path = data_dir / "customers.json"
    path.write_text(json.dumps(list(reversed(json.loads(path.read_text(encoding="utf-8"))))), encoding="utf-8")

    response = client.get("/drivers", headers=admin[1])

    assert response.status_code == 200
    assert response.json() == [
        {"id": zoe[0], "name": "Zoe Driver", "phone": "250-555-0100"},
        {"id": amy[0], "name": "Amy Driver", "phone": "250-555-0100"},
    ]
    for driver in response.json():
        DriverRead.model_validate(driver, strict=True)


def test_drivers_is_empty_without_active_drivers(client, admin, make_account):
    make_account("driver", active=False)
    assert client.get("/drivers", headers=admin[1]).json() == []


def test_customer_sees_assignment_and_driver_name_snapshot(client, admin, make_account, ready_order):
    customer = make_account("customer")
    order_id = ready_order(customer=customer)["order_id"]
    driver_id, driver_headers = make_account("driver", name="Dana Driver")
    customer_url = f"/customers/{customer[0]}/orders/{order_id}"
    assert create(client, admin, order_id).status_code == 201
    pending = client.get(customer_url, headers=customer[1]).json()
    assert pending["delivery"] == {"delivery_id": 1, "status": "pending", "driver_name": None}

    assert assign_driver(client, admin, 1, driver_id).status_code == 200
    renamed = client.patch(f"/customers/{driver_id}", headers=driver_headers, json={"name": "Dana Renamed"})
    assert renamed.status_code == 200 and renamed.json()["name"] == "Dana Renamed"

    view = client.get(customer_url, headers=customer[1])
    assert view.status_code == 200
    assert view.json()["status"] == "ready_for_pickup"
    assert view.json()["delivery"] == {"delivery_id": 1, "status": "assigned", "driver_name": "Dana Driver"}
    assert "deliveries" not in view.json() and "driver_id" not in view.json()["delivery"]
    assert client.get("/deliveries/1", headers=driver_headers).json()["driver_name"] == "Dana Driver"
    assert client.get("/drivers", headers=admin[1]).json() == [
        {"id": driver_id, "name": "Dana Renamed", "phone": "250-555-0100"}]


def request(http, method, path, headers, body, *, order_id=1, delivery_id=1):
    url = path.format(order_id=order_id, delivery_id=delivery_id)
    return http.request(method, url, headers=headers, json=body)


@pytest.mark.parametrize("role,active,operations,expected", [
    (None, True, OPERATIONS, 401),
    ("customer", True, OPERATIONS, 403),
    ("restaurant_owner", True, OPERATIONS, 403),
    ("driver", True, ADMIN_ONLY, 403),
    ("driver", False, OPERATIONS, 403),
    ("admin", False, OPERATIONS, 403),
    ("admin", True, [("get", "/drivers/me/deliveries", None)], 403),
])
@pytest.mark.parametrize("invalid", [False, True])
def test_role_matrix_and_guards_precede_validation(
    anonymous_client, admin, make_account, ready_order, data_dir, role, active, operations, expected, invalid,
):
    order_id = ready_order()["order_id"]
    assert create(anonymous_client, admin, order_id).status_code == 201
    driver_id = make_account("driver")[0]
    headers = {} if role is None else make_account(role, active=active)[1]
    before = snapshot(data_dir)
    for method, path, body in operations:
        if invalid:
            url = path.format(order_id="abc", delivery_id="abc")
            if path == "/deliveries":
                url += "?status=shipped"
            body = None if body is None else {"driver_id": "abc", "extra": True}
            response = anonymous_client.request(method, url, headers=headers, json=body)
        else:
            body = None if body is None else {"driver_id": driver_id}
            response = request(anonymous_client, method, path, headers, body, order_id=order_id)
        assert response.status_code == expected, (method, path)
        assert response.json() == {"detail": "Invalid credentials" if expected == 401 else "Forbidden"}
    assert snapshot(data_dir) == before


@pytest.mark.parametrize("identifier", ["0", "-1", "abc"])
@pytest.mark.parametrize("method,path,body", [op for op in OPERATIONS if "{" in op[1]])
def test_invalid_path_ids_return_422(client, admin, data_dir, method, path, body, identifier):
    (data_dir / "orders.json").write_text("[]", encoding="utf-8")
    url = path.format(order_id=identifier, delivery_id=identifier)
    response = client.request(method, url, headers=admin[1], json=body)
    assert response.status_code == 422 and isinstance(response.json()["detail"], list)


@pytest.mark.parametrize("action", ["create", "assign"])
def test_failed_write_returns_500_and_leaves_storage_unchanged(
    admin, make_account, ready_order, data_dir, monkeypatch, action,
):
    order_id = ready_order()["order_id"]
    driver_id = make_account("driver")[0]
    if action == "assign":
        order_repo.create_delivery(order_id, lambda record: None)
    before = snapshot(data_dir)

    def fail_replace(*_args, **_kwargs):
        raise OSError("injected write failure")

    monkeypatch.setattr(json_store.os, "replace", fail_replace)
    with TestClient(app, headers=admin[1], raise_server_exceptions=False) as http:
        if action == "create":
            response = http.post(f"/orders/{order_id}/deliveries")
        else:
            response = http.put("/deliveries/1/driver", json={"driver_id": driver_id})
    assert response.status_code == 500 and response.text == "Internal Server Error"
    assert snapshot(data_dir) == before


@pytest.mark.parametrize("content", ["{broken", "{}", '[{"order_id":1}]'])
def test_corrupt_orders_file_is_500_for_admin_reads_and_writes(admin, make_account, data_dir, content):
    driver_id = make_account("driver")[0]
    path = data_dir / "orders.json"
    path.write_text(content, encoding="utf-8")
    with TestClient(app, headers=admin[1], raise_server_exceptions=False) as http:
        for method, url, body in [op for op in ADMIN_ONLY if op[1] != "/drivers"]:
            body = None if body is None else {"driver_id": driver_id}
            response = request(http, method, url, {}, body)
            assert response.status_code == 500 and response.text == "Internal Server Error", url
    assert path.read_text(encoding="utf-8") == content


EXPECTED_CODES = {
    ("post", "/orders/{order_id}/deliveries"): {"201", "401", "403", "404", "409", "422", "500"},
    ("get", "/deliveries"): {"200", "401", "403", "422", "500"},
    ("get", "/deliveries/{delivery_id}"): {"200", "401", "403", "404", "422", "500"},
    ("put", "/deliveries/{delivery_id}/driver"): {"200", "401", "403", "404", "409", "422", "500"},
    ("get", "/drivers"): {"200", "401", "403", "500"},
    ("get", "/drivers/me/deliveries"): {"200", "401", "403", "500"},
}


def test_openapi_contract(client, admin, make_account, ready_order):
    assert client.get("/docs").status_code == 200
    spec = client.get("/openapi.json").json()
    for method, path, _ in OPERATIONS:
        operation = spec["paths"][path][method]
        assert operation["summary"] and operation["description"]
        assert operation["tags"] == ["Deliveries"]
        assert operation["security"] == [{"HTTPBearer": []}]
        assert set(operation["responses"]) == EXPECTED_CODES[(method, path)], path
        for parameter in operation.get("parameters", []):
            assert parameter["description"] and parameter["schema"]["examples"]
        if "422" in operation["responses"]:
            schema = operation["responses"]["422"]["content"]["application/json"]["schema"]
            assert schema["$ref"].endswith("/HTTPValidationError")
        success = next(code for code in ("200", "201") if code in operation["responses"])
        example = operation["responses"][success]["content"]["application/json"]["example"]
        model = DriverRead if path == "/drivers" else Delivery
        for record in example if isinstance(example, list) else [example]:
            model.model_validate(record, strict=True)
        assert "text/plain" in operation["responses"]["500"]["content"]

    # The documented assignment body executes against a real pending delivery.
    # Accounts so far: manager 1, admin 2, the order's customer 3; the driver becomes 4.
    assert create(client, admin, ready_order()["order_id"]).status_code == 201
    driver_id = make_account("driver")[0]
    put = spec["paths"]["/deliveries/{delivery_id}/driver"]["put"]
    body = put["requestBody"]["content"]["application/json"]["examples"]["assignDriver"]["value"]
    assert body == {"driver_id": driver_id}
    response = client.put("/deliveries/1/driver", headers=admin[1], json=body)
    assert response.status_code == 200
    assert (response.json()["status"], response.json()["driver_id"]) == ("assigned", driver_id)
