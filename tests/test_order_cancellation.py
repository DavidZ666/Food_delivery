"""Customer and management order cancellation endpoints (#144)."""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.repositories import json_store, order_repo
from app.schemas.order import Order
from app.services.order_lifecycle import transition_order
from tests.test_delivery_storage import assign, complete, pickup, require_ready


MANAGEMENT_PATH = "/orders/{order_id}/cancel"
CUSTOMER_PATH = "/customers/{customer_id}/orders/{order_id}/cancel"


def move_to(order_id, status):
    """Drive a placed order to status through the lifecycle and delivery storage.

    "pending_delivery" is a ready_for_pickup order with an active (pending) delivery.
    """
    if status == "placed":
        return
    if status == "cancelled":
        transition_order(order_id, "cancelled", "customer")
        return
    transition_order(order_id, "preparing", "management")
    if status == "preparing":
        return
    transition_order(order_id, "ready_for_pickup", "management")
    if status == "ready_for_pickup":
        return
    _, created = order_repo.create_delivery(order_id, require_ready)
    changes = {"pending_delivery": (), "out_for_delivery": (assign, pickup),
               "delivered": (assign, pickup, complete)}[status]
    for change in changes:
        order_repo.update_delivery(created["delivery_id"], change)


def stored(data_dir):
    return (data_dir / "orders.json").read_bytes()


def test_customer_cancels_own_placed_order(client, make_account, place_order):
    customer_id, headers = customer = make_account("customer")
    order = place_order(customer=customer)
    order_id = order["order_id"]

    response = client.post(CUSTOMER_PATH.format(customer_id=customer_id, order_id=order_id), headers=headers)

    assert response.status_code == 200
    cancelled = response.json()
    assert cancelled["status"] == "cancelled"
    assert [entry["status"] for entry in cancelled["status_history"]] == ["placed", "cancelled"]
    for key in order.keys() - {"status", "status_history"}:
        assert cancelled[key] == order[key]
    # The cancelled order stays in the customer's history and in management reads.
    assert client.get(f"/customers/{customer_id}/orders/{order_id}", headers=headers).json() == cancelled
    assert client.get(f"/customers/{customer_id}/orders", headers=headers).json() == [cancelled]
    assert client.get(f"/orders/{order_id}").json() == cancelled


@pytest.mark.parametrize("status", [
    "preparing", "ready_for_pickup", "out_for_delivery", "delivered", "cancelled",
])
def test_customer_cannot_cancel_after_placed(client, make_account, place_order, data_dir, status):
    customer_id, headers = customer = make_account("customer")
    order_id = place_order(customer=customer)["order_id"]
    move_to(order_id, status)
    before = stored(data_dir)

    response = client.post(CUSTOMER_PATH.format(customer_id=customer_id, order_id=order_id), headers=headers)

    assert response.status_code == 409
    assert response.json() == {"detail": f"Cannot change order status from {status} to cancelled"}
    assert stored(data_dir) == before


def test_customer_cannot_cancel_another_customers_order(client, make_account, place_order, data_dir):
    owner = make_account("customer")
    order_id = place_order(customer=owner)["order_id"]
    other_id, other_headers = make_account("customer")
    before = stored(data_dir)

    response = client.post(CUSTOMER_PATH.format(customer_id=other_id, order_id=order_id), headers=other_headers)

    # Same answer as reading it: existence is not revealed.
    read = client.get(f"/customers/{other_id}/orders/{order_id}", headers=other_headers)
    assert response.status_code == read.status_code == 404
    assert response.json() == read.json() == {"detail": "Order not found"}
    assert stored(data_dir) == before


def test_customer_unknown_order_is_404(client, make_account, place_order, data_dir):
    customer_id, headers = customer = make_account("customer")
    place_order(customer=customer)
    before = stored(data_dir)

    response = client.post(CUSTOMER_PATH.format(customer_id=customer_id, order_id=999), headers=headers)

    assert response.status_code == 404 and response.json() == {"detail": "Order not found"}
    assert stored(data_dir) == before


@pytest.mark.parametrize("role", ["restaurant_owner", "admin"])
@pytest.mark.parametrize("status", ["placed", "preparing"])
def test_management_cancels_placed_or_preparing(client, make_account, place_order, role, status):
    customer = make_account("customer")
    order = place_order(customer=customer)
    order_id = order["order_id"]
    move_to(order_id, status)
    _, headers = make_account(role)

    response = client.post(MANAGEMENT_PATH.format(order_id=order_id), headers=headers)

    assert response.status_code == 200
    cancelled = response.json()
    assert cancelled["status"] == "cancelled"
    expected = ["placed", "cancelled"] if status == "placed" else ["placed", "preparing", "cancelled"]
    assert [entry["status"] for entry in cancelled["status_history"]] == expected
    for key in order.keys() - {"status", "status_history"}:
        assert cancelled[key] == order[key]
    customer_view = client.get(f"/customers/{customer[0]}/orders/{order_id}", headers=customer[1])
    assert customer_view.status_code == 200 and customer_view.json() == cancelled


@pytest.mark.parametrize("status,current", [
    ("ready_for_pickup", "ready_for_pickup"),
    # An order with an active delivery is never cancellable.
    ("pending_delivery", "ready_for_pickup"),
    ("out_for_delivery", "out_for_delivery"),
    ("delivered", "delivered"),
    ("cancelled", "cancelled"),
])
def test_management_cannot_cancel_later_statuses(client, place_order, data_dir, status, current):
    order_id = place_order()["order_id"]
    move_to(order_id, status)
    before = stored(data_dir)

    response = client.post(MANAGEMENT_PATH.format(order_id=order_id))

    assert response.status_code == 409
    assert response.json() == {"detail": f"Cannot change order status from {current} to cancelled"}
    assert stored(data_dir) == before


def test_management_unknown_order_is_404(client, place_order, data_dir):
    place_order()
    before = stored(data_dir)
    response = client.post(MANAGEMENT_PATH.format(order_id=999))
    assert response.status_code == 404 and response.json() == {"detail": "Order not found"}
    assert stored(data_dir) == before


@pytest.mark.parametrize("order_id", ["0", "-1", "abc"])
def test_invalid_order_ids_are_422(client, make_account, order_id):
    customer_id, headers = make_account("customer")
    for url, request_headers in [
        (MANAGEMENT_PATH.format(order_id=order_id), {}),
        (CUSTOMER_PATH.format(customer_id=customer_id, order_id=order_id), headers),
    ]:
        response = client.post(url, headers=request_headers)
        assert response.status_code == 422 and isinstance(response.json()["detail"], list)


@pytest.mark.parametrize("path", [MANAGEMENT_PATH, CUSTOMER_PATH])
def test_failed_write_returns_500_and_order_unchanged(
    make_account, place_order, data_dir, manager_headers, monkeypatch, path,
):
    customer_id, headers = customer = make_account("customer")
    order_id = place_order(customer=customer)["order_id"]
    before = {item.name: item.read_bytes() for item in data_dir.iterdir()}
    request_headers = manager_headers if path == MANAGEMENT_PATH else headers

    def fail_replace(*_args, **_kwargs):
        raise OSError("injected write failure")

    monkeypatch.setattr(json_store.os, "replace", fail_replace)
    with TestClient(app, headers=request_headers, raise_server_exceptions=False) as http:
        response = http.post(path.format(customer_id=customer_id, order_id=order_id))

    assert response.status_code == 500 and response.text == "Internal Server Error"
    assert {item.name: item.read_bytes() for item in data_dir.iterdir()} == before
    assert order_repo.get_by_id(order_id)["status"] == "placed"


@pytest.mark.parametrize("role,active,expected", [
    (None, True, 401), ("customer", True, 403), ("driver", True, 403),
    ("restaurant_owner", False, 403), ("admin", False, 403),
])
@pytest.mark.parametrize("invalid", [False, True])
def test_management_guards_precede_validation(
    anonymous_client, make_account, place_order, data_dir, role, active, expected, invalid,
):
    order_id = place_order()["order_id"]
    headers = {} if role is None else make_account(role, active=active)[1]
    before = stored(data_dir)

    response = anonymous_client.post(MANAGEMENT_PATH.format(order_id="abc" if invalid else order_id), headers=headers)

    assert response.status_code == expected
    assert response.json() == {"detail": "Invalid credentials" if expected == 401 else "Forbidden"}
    assert stored(data_dir) == before


@pytest.mark.parametrize("role,active,expected", [
    (None, True, 401), ("admin", True, 403), ("restaurant_owner", True, 403),
    ("driver", True, 403), ("customer", True, 403), ("customer", False, 403),
])
@pytest.mark.parametrize("invalid", [False, True])
def test_customer_guards_precede_validation(
    anonymous_client, make_account, place_order, data_dir, role, active, expected, invalid,
):
    customer = make_account("customer")
    order_id = place_order(customer=customer)["order_id"]
    # An active customer here is a different customer: no access to the owner's path.
    headers = {} if role is None else make_account(role, active=active)[1]
    before = stored(data_dir)

    url = CUSTOMER_PATH.format(customer_id=customer[0], order_id="abc" if invalid else order_id)
    response = anonymous_client.post(url, headers=headers)

    assert response.status_code == expected
    assert response.json() == {"detail": "Invalid credentials" if expected == 401 else "Forbidden"}
    assert stored(data_dir) == before


def test_deactivated_owner_cannot_cancel_own_order(anonymous_client, make_account, place_order, data_dir):
    customer_id, headers = customer = make_account("customer")
    order_id = place_order(customer=customer)["order_id"]
    deactivated = anonymous_client.post(f"/customers/{customer_id}/deactivate", headers=headers)
    assert deactivated.status_code == 200, deactivated.text
    before = stored(data_dir)

    response = anonymous_client.post(CUSTOMER_PATH.format(customer_id=customer_id, order_id=order_id), headers=headers)

    assert response.status_code == 403 and response.json() == {"detail": "Forbidden"}
    assert stored(data_dir) == before


def test_openapi_documents_both_cancel_routes(client):
    spec = client.get("/openapi.json").json()
    for path, tag in [(MANAGEMENT_PATH, "Order management"),
                      (CUSTOMER_PATH, "Orders")]:
        operation = spec["paths"][path]["post"]
        assert operation["summary"] and operation["description"]
        assert operation["tags"] == [tag]
        assert operation["security"] == [{"HTTPBearer": []}]
        assert "requestBody" not in operation
        assert set(operation["responses"]) == {"200", "401", "403", "404", "409", "422", "500"}
        assert operation["responses"]["200"]["content"]["application/json"]["schema"]["$ref"].endswith("/Order")
        assert "text/plain" in operation["responses"]["500"]["content"]
        conflict = operation["responses"]["409"]["content"]["application/json"]["example"]
        assert conflict["detail"].startswith("Cannot change order status from ")
        not_found = operation["responses"]["404"]["content"]["application/json"]["example"]
        assert not_found == {"detail": "Order not found"}
    example = spec["paths"][MANAGEMENT_PATH]["post"]["responses"]["200"]["content"]["application/json"]["example"]
    assert Order.model_validate(example, strict=True).status == "cancelled"
