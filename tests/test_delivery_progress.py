"""Delivery pickup, completion and cancellation (#153): delivery and order move in one atomic write."""
import json

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.repositories import json_store, order_repo
from app.schemas.delivery import Delivery
from tests.test_delivery_dispatch import (  # noqa: F401 - admin and ready_order are fixtures
    admin, assign_driver, create, ready_order, snapshot, statuses,
)


STATUS_URL = "/deliveries/{delivery_id}/status"
CANCEL_URL = "/deliveries/{delivery_id}/cancel"
OPERATIONS = [("post", STATUS_URL, {"status": "picked_up"}), ("post", CANCEL_URL, None)]


def advance(client, headers, target, delivery_id=1):
    return client.post(STATUS_URL.format(delivery_id=delivery_id), headers=headers, json={"status": target})


def cancel(client, headers, delivery_id=1):
    return client.post(CANCEL_URL.format(delivery_id=delivery_id), headers=headers)


@pytest.fixture
def dispatched(client, admin, make_account, ready_order):
    """dispatched(state, customer=None) -> (order, driver): one delivery (ID 1) brought to state via the API."""
    def make(state, customer=None):
        order = ready_order(customer=customer)
        driver = make_account("driver", name="Dana Driver")
        assert create(client, admin, order["order_id"]).status_code == 201
        steps = {
            "pending": [], "assigned": ["assign"], "picked_up": ["assign", "picked_up"],
            "delivered": ["assign", "picked_up", "delivered"], "cancelled_pending": ["cancel"],
            "cancelled": ["assign", "cancel"],
        }[state]
        for step in steps:
            if step == "assign":
                response = assign_driver(client, admin, 1, driver[0])
            elif step == "cancel":
                response = cancel(client, admin[1])
            else:
                response = advance(client, admin[1], step)
            assert response.status_code == 200, (step, response.text)
        return order, driver

    return make


def stored_order(data_dir, order_id):
    return next(record for record in json.loads((data_dir / "orders.json").read_text(encoding="utf-8"))
                if record["order_id"] == order_id)


def test_driver_picks_up_and_delivers_updating_both_objects_and_histories(
    client, admin, make_account, dispatched, data_dir,
):
    customer = make_account("customer")
    order, driver = dispatched("assigned", customer=customer)
    order_id = order["order_id"]
    customer_url = f"/customers/{customer[0]}/orders/{order_id}"

    picked = advance(client, driver[1], "picked_up")

    assert picked.status_code == 200
    body = picked.json()
    Delivery.model_validate(body, strict=True)
    assert (body["delivery_id"], body["order_id"], body["status"]) == (1, order_id, "picked_up")
    assert (body["driver_id"], body["driver_name"]) == (driver[0], "Dana Driver")
    assert statuses(body["status_history"]) == ["pending", "assigned", "picked_up"]
    managed = client.get(f"/orders/{order_id}", headers=admin[1]).json()
    assert managed["status"] == "out_for_delivery"
    assert managed["status_history"][:-1] == order["status_history"]
    # One write: the order and delivery history entries share the same timestamp.
    assert managed["status_history"][-1] == {"status": "out_for_delivery", "at": body["status_history"][-1]["at"]}
    view = client.get(customer_url, headers=customer[1]).json()
    assert view["status"] == "out_for_delivery"
    assert view["delivery"] == {"delivery_id": 1, "status": "picked_up", "driver_name": "Dana Driver"}

    delivered = advance(client, driver[1], "delivered")

    assert delivered.status_code == 200
    final = delivered.json()
    assert final["status"] == "delivered"
    assert statuses(final["status_history"]) == ["pending", "assigned", "picked_up", "delivered"]
    assert final["status_history"][:3] == body["status_history"]
    managed = client.get(f"/orders/{order_id}", headers=admin[1]).json()
    assert statuses(managed["status_history"]) == [
        "placed", "preparing", "ready_for_pickup", "out_for_delivery", "delivered"]
    assert managed["status_history"][-1]["at"] == final["status_history"][-1]["at"]
    view = client.get(customer_url, headers=customer[1]).json()
    assert view["status"] == "delivered"
    assert view["delivery"] == {"delivery_id": 1, "status": "delivered", "driver_name": "Dana Driver"}
    # Checkout snapshot fields are untouched; only status and history changed.
    unchanged = {key: value for key, value in order.items() if key not in {"status", "status_history", "delivery"}}
    assert {key: view[key] for key in unchanged} == unchanged
    assert client.get("/deliveries/1", headers=driver[1]).json() == final
    assert client.get("/drivers/me/deliveries", headers=driver[1]).json() == [final]
    saved = stored_order(data_dir, order_id)
    assert "delivery" not in saved and saved["deliveries"][0]["status"] == "delivered"


def test_admin_may_progress_any_delivery(client, admin, dispatched):
    order, _driver = dispatched("assigned")
    assert advance(client, admin[1], "picked_up").json()["status"] == "picked_up"
    response = advance(client, admin[1], "delivered")
    assert response.status_code == 200 and response.json()["status"] == "delivered"
    assert client.get(f"/orders/{order['order_id']}", headers=admin[1]).json()["status"] == "delivered"


INVALID_STEPS = [
    ("pending", "picked_up", "pending"),
    ("pending", "delivered", "pending"),
    ("assigned", "delivered", "assigned"),
    ("picked_up", "picked_up", "picked_up"),
    ("delivered", "delivered", "delivered"),
    ("delivered", "picked_up", "delivered"),
    ("cancelled_pending", "picked_up", "cancelled"),
    ("cancelled", "picked_up", "cancelled"),
    ("cancelled", "delivered", "cancelled"),
]


# An unassigned delivery belongs to no driver, so only an admin reaches its 409 (drivers get 403 below).
@pytest.mark.parametrize("state,target,current,actor", [
    (*step, actor) for step in INVALID_STEPS for actor in ("admin", "driver")
    if actor == "admin" or step[0] not in {"pending", "cancelled_pending"}
])
def test_invalid_steps_are_409_and_write_nothing(client, admin, dispatched, data_dir, state, target, current, actor):
    _order, driver = dispatched(state)
    before = snapshot(data_dir)

    response = advance(client, (admin if actor == "admin" else driver)[1], target)

    assert response.status_code == 409
    assert response.json() == {"detail": f"Cannot change delivery status from {current} to {target}"}
    assert snapshot(data_dir) == before


@pytest.mark.parametrize("state,target", [
    ("pending", "picked_up"), ("assigned", "picked_up"), ("assigned", "delivered"),
    ("picked_up", "delivered"), ("delivered", "delivered"),
])
def test_other_driver_is_403_before_any_transition_check(client, make_account, dispatched, data_dir, state, target):
    dispatched(state)
    _, other = make_account("driver", name="Sam Second")
    before = snapshot(data_dir)

    response = advance(client, other, target)

    assert response.status_code == 403 and response.json() == {"detail": "Forbidden"}
    assert snapshot(data_dir) == before


def test_previous_driver_loses_access_after_reassignment(client, admin, make_account, dispatched, data_dir):
    _order, first = dispatched("assigned")
    second = make_account("driver", name="Sam Second")
    assert assign_driver(client, admin, 1, second[0]).status_code == 200
    before = snapshot(data_dir)
    assert advance(client, first[1], "picked_up").status_code == 403
    assert snapshot(data_dir) == before
    assert advance(client, second[1], "picked_up").json()["driver_name"] == "Sam Second"


@pytest.mark.parametrize("state", ["pending", "assigned"])
def test_cancel_then_redispatch_and_complete(client, admin, make_account, dispatched, data_dir, state):
    customer = make_account("customer")
    order, driver = dispatched(state, customer=customer)
    order_id = order["order_id"]

    cancelled = cancel(client, admin[1])

    assert cancelled.status_code == 200
    body = cancelled.json()
    Delivery.model_validate(body, strict=True)
    assert body["status"] == "cancelled"
    assert statuses(body["status_history"]) == (["pending", "cancelled"] if state == "pending"
                                                else ["pending", "assigned", "cancelled"])
    # The order is untouched so a new delivery can be created for it.
    managed = client.get(f"/orders/{order_id}", headers=admin[1]).json()
    assert managed["status"] == "ready_for_pickup" and managed["status_history"] == order["status_history"]
    view = client.get(f"/customers/{customer[0]}/orders/{order_id}", headers=customer[1]).json()
    assert view["delivery"]["status"] == "cancelled"

    before = snapshot(data_dir)
    again = cancel(client, admin[1])
    assert again.status_code == 409 and again.json() == {"detail": "Delivery can no longer be cancelled"}
    assert advance(client, admin[1], "picked_up").status_code == 409
    assert snapshot(data_dir) == before

    created = create(client, admin, order_id)
    assert created.status_code == 201 and created.json()["delivery_id"] == 2
    assert assign_driver(client, admin, 2, driver[0]).status_code == 200
    assert advance(client, driver[1], "picked_up", delivery_id=2).status_code == 200
    assert advance(client, driver[1], "delivered", delivery_id=2).status_code == 200
    view = client.get(f"/customers/{customer[0]}/orders/{order_id}", headers=customer[1]).json()
    assert view["status"] == "delivered"
    assert view["delivery"] == {"delivery_id": 2, "status": "delivered", "driver_name": "Dana Driver"}
    assert [d["status"] for d in stored_order(data_dir, order_id)["deliveries"]] == ["cancelled", "delivered"]


@pytest.mark.parametrize("state", ["picked_up", "delivered", "cancelled"])
def test_cancel_after_pickup_or_when_finished_is_409(client, admin, dispatched, data_dir, state):
    dispatched(state)
    before = snapshot(data_dir)
    response = cancel(client, admin[1])
    assert response.status_code == 409 and response.json() == {"detail": "Delivery can no longer be cancelled"}
    assert snapshot(data_dir) == before


@pytest.mark.parametrize("role", ["admin", "driver"])
def test_unknown_delivery_is_404(client, admin, make_account, dispatched, data_dir, role):
    dispatched("assigned")
    headers = admin[1] if role == "admin" else make_account("driver")[1]
    before = snapshot(data_dir)
    responses = [advance(client, headers, "picked_up", delivery_id=999)]
    if role == "admin":
        responses.append(cancel(client, headers, delivery_id=999))
    for response in responses:
        assert response.status_code == 404 and response.json() == {"detail": "Delivery not found"}
    assert snapshot(data_dir) == before


@pytest.mark.parametrize("body", [
    {}, {"status": "pending"}, {"status": "assigned"}, {"status": "cancelled"}, {"status": "PICKED_UP"},
    {"status": None}, {"status": "picked_up", "extra": True}, [], "picked_up",
])
def test_status_rejects_invalid_bodies(client, admin, dispatched, data_dir, body):
    dispatched("assigned")
    before = snapshot(data_dir)
    response = client.post("/deliveries/1/status", headers=admin[1], json=body)
    assert response.status_code == 422 and isinstance(response.json()["detail"], list)
    assert snapshot(data_dir) == before


@pytest.mark.parametrize("identifier", ["0", "-1", "abc"])
@pytest.mark.parametrize("method,path,body", OPERATIONS)
def test_invalid_path_ids_return_422(client, admin, dispatched, data_dir, method, path, body, identifier):
    dispatched("assigned")
    before = snapshot(data_dir)
    response = client.request(method, path.format(delivery_id=identifier), headers=admin[1], json=body)
    assert response.status_code == 422 and isinstance(response.json()["detail"], list)
    assert snapshot(data_dir) == before


@pytest.mark.parametrize("role,active,operations,expected", [
    (None, True, OPERATIONS, 401),
    ("customer", True, OPERATIONS, 403),
    ("restaurant_owner", True, OPERATIONS, 403),
    ("driver", True, [OPERATIONS[1]], 403),
    ("driver", False, OPERATIONS, 403),
    ("admin", False, OPERATIONS, 403),
])
@pytest.mark.parametrize("invalid", [False, True])
def test_role_matrix_and_guards_precede_validation(
    anonymous_client, make_account, dispatched, data_dir, role, active, operations, expected, invalid,
):
    dispatched("assigned")
    headers = {} if role is None else make_account(role, active=active)[1]
    before = snapshot(data_dir)
    for method, path, body in operations:
        if invalid:
            url = path.format(delivery_id="abc")
            body = None if body is None else {"status": "shipped", "extra": True}
        else:
            url = path.format(delivery_id=1)
        response = anonymous_client.request(method, url, headers=headers, json=body)
        assert response.status_code == expected, (method, path)
        assert response.json() == {"detail": "Invalid credentials" if expected == 401 else "Forbidden"}
    assert snapshot(data_dir) == before


def test_assigned_driver_cannot_cancel_their_own_delivery(client, dispatched, data_dir):
    _order, driver = dispatched("assigned")
    before = snapshot(data_dir)
    response = cancel(client, driver[1])
    assert response.status_code == 403 and response.json() == {"detail": "Forbidden"}
    assert snapshot(data_dir) == before


@pytest.mark.parametrize("state,action", [
    ("picked_up", "delivered"), ("assigned", "picked_up"), ("assigned", "cancel"),
])
def test_failed_write_returns_500_and_leaves_both_objects_unchanged(
    admin, dispatched, data_dir, monkeypatch, state, action,
):
    order, driver = dispatched(state)
    before = snapshot(data_dir)

    def fail_replace(*_args, **_kwargs):
        raise OSError("injected write failure")

    headers = admin[1] if action == "cancel" else driver[1]
    with monkeypatch.context() as patch, TestClient(app, headers=headers, raise_server_exceptions=False) as http:
        patch.setattr(json_store.os, "replace", fail_replace)
        if action == "cancel":
            response = http.post("/deliveries/1/cancel")
        else:
            response = http.post("/deliveries/1/status", json={"status": action})
    assert response.status_code == 500 and response.text == "Internal Server Error"
    assert snapshot(data_dir) == before
    saved_order, saved_delivery = order_repo.find_delivery(1)
    expected_order = "out_for_delivery" if state == "picked_up" else "ready_for_pickup"
    assert (saved_order["status"], saved_delivery["status"]) == (expected_order, state)
    assert saved_order["order_id"] == order["order_id"]


EXPECTED_CODES = {
    ("post", STATUS_URL): {"200", "401", "403", "404", "409", "422", "500"},
    ("post", CANCEL_URL): {"200", "401", "403", "404", "409", "422", "500"},
}


def test_openapi_contract_and_status_example_executes(client, admin, dispatched):
    spec = client.get("/openapi.json").json()
    for method, path, _ in OPERATIONS:
        operation = spec["paths"][path][method]
        assert operation["summary"] and operation["description"]
        assert operation["tags"] == ["Deliveries"]
        assert operation["security"] == [{"HTTPBearer": []}]
        assert set(operation["responses"]) == EXPECTED_CODES[(method, path)], path
        for parameter in operation.get("parameters", []):
            assert parameter["description"] and parameter["schema"]["examples"]
        schema = operation["responses"]["422"]["content"]["application/json"]["schema"]
        assert schema["$ref"].endswith("/HTTPValidationError")
        Delivery.model_validate(operation["responses"]["200"]["content"]["application/json"]["example"], strict=True)
        assert "text/plain" in operation["responses"]["500"]["content"]
    assert "requestBody" not in spec["paths"][CANCEL_URL]["post"]

    examples = spec["paths"][STATUS_URL]["post"]["requestBody"]["content"]["application/json"]["examples"]
    assert [example["value"] for example in examples.values()] == [{"status": "picked_up"}, {"status": "delivered"}]
    dispatched("assigned")
    for example in examples.values():
        response = client.post("/deliveries/1/status", headers=admin[1], json=example["value"])
        assert response.status_code == 200 and response.json()["status"] == example["value"]["status"]
