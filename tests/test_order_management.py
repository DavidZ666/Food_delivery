"""Management order API (#141), using real checkout and temporary JSON storage."""
import json

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.repositories import json_store, order_repo
from app.schemas.order import Order
from app.services.order_lifecycle import transition_order
from tests.test_delivery_storage import assign, complete, pickup, require_ready


OPERATIONS = [
    ("get", "/orders", None),
    ("get", "/orders/{order_id}", None),
    ("post", "/orders/{order_id}/status", {"status": "preparing"}),
]


def test_lists_sorted_snapshots_with_intersecting_filters(client, place_order, data_dir):
    first = place_order(restaurant_id=101)
    second = place_order(restaurant_id=102)
    third = place_order(restaurant_id=101)
    second = transition_order(second["order_id"], "preparing", "management").model_dump()
    third = transition_order(third["order_id"], "preparing", "management").model_dump()
    path = data_dir / "orders.json"
    # Storage order must not accidentally make an unsorted implementation pass.
    records = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps(list(reversed(records))), encoding="utf-8")
    before = path.read_bytes()

    for params, expected in [
        ({}, [first, second, third]),
        ({"status": "placed"}, [first]),
        ({"status": "preparing"}, [second, third]),
        ({"restaurant_id": 101}, [first, third]),
        ({"restaurant_id": 101, "status": "preparing"}, [third]),
        ({"restaurant_id": 102, "status": "placed"}, []),
        ({"restaurant_id": 999}, []),
        ({"status": "delivered"}, []),
    ]:
        response = client.get("/orders", params=params)
        assert response.status_code == 200
        assert response.json() == expected
    assert path.read_bytes() == before


def test_empty_store_returns_empty_list(client, data_dir):
    (data_dir / "orders.json").write_text("[]", encoding="utf-8")
    assert client.get("/orders").json() == []


def test_legacy_reads_normalize_history_and_hide_metadata(client, place_order, data_dir):
    order = place_order()
    path = data_dir / "orders.json"
    records = json.loads(path.read_text(encoding="utf-8"))
    records[0].pop("status_history")
    records[0]["metadata"] = {"source": "legacy"}
    path.write_text(json.dumps(records), encoding="utf-8")
    before = path.read_bytes()

    assert client.get("/orders").json() == [order]
    response = client.get(f"/orders/{order['order_id']}")
    assert response.status_code == 200 and response.json() == order
    assert path.read_bytes() == before


def test_progressing_a_legacy_order_with_metadata_returns_the_public_order(client, place_order, data_dir):
    order = place_order()
    path = data_dir / "orders.json"
    records = json.loads(path.read_text(encoding="utf-8"))
    records[0]["metadata"] = {"source": "legacy"}
    path.write_text(json.dumps(records), encoding="utf-8")

    response = client.post(f"/orders/{order['order_id']}/status", json={"status": "preparing"})

    assert response.status_code == 200
    assert response.json()["status"] == "preparing"
    assert "metadata" not in response.json()


@pytest.mark.parametrize("role", ["restaurant_owner", "admin"])
def test_management_progression_is_visible_to_customer(client, make_account, place_order, role):
    customer = make_account("customer")
    order = place_order(customer=customer)
    _, headers = make_account(role)
    order_id = order["order_id"]
    expected_history = ["placed"]

    for target in ("preparing", "ready_for_pickup"):
        response = client.post(f"/orders/{order_id}/status", headers=headers, json={"status": target})
        assert response.status_code == 200
        updated = response.json()
        expected_history.append(target)
        assert updated["status"] == target
        assert [entry["status"] for entry in updated["status_history"]] == expected_history
        for key in order.keys() - {"status", "status_history"}:
            assert updated[key] == order[key]
        assert client.get(f"/orders/{order_id}", headers=headers).json() == updated
        assert client.get("/orders", headers=headers).json() == [updated]
        customer_view = client.get(
            f"/customers/{customer[0]}/orders/{order_id}", headers=customer[1])
        assert customer_view.status_code == 200 and customer_view.json() == updated


@pytest.mark.parametrize("current,target", [
    ("placed", "ready_for_pickup"),
    ("preparing", "preparing"),
    ("cancelled", "preparing"),
    ("cancelled", "ready_for_pickup"),
    ("delivered", "preparing"),
])
def test_invalid_transitions_return_409_without_writing(client, place_order, data_dir, current, target):
    order_id = place_order()["order_id"]
    if current == "cancelled":
        transition_order(order_id, "cancelled", "customer")
    elif current in {"preparing", "delivered"}:
        transition_order(order_id, "preparing", "management")
        if current == "delivered":
            transition_order(order_id, "ready_for_pickup", "management")
            # #150 storage requires delivered orders to move with their delivery record.
            _, created = order_repo.create_delivery(order_id, require_ready)
            for change in (assign, pickup, complete):
                order_repo.update_delivery(created["delivery_id"], change)
    path = data_dir / "orders.json"
    before = path.read_bytes()

    response = client.post(f"/orders/{order_id}/status", json={"status": target})

    assert response.status_code == 409
    assert response.json() == {"detail": f"Cannot change order status from {current} to {target}"}
    assert path.read_bytes() == before


@pytest.mark.parametrize("method,path,body", OPERATIONS[1:])
def test_unknown_order_returns_404_without_writing(client, place_order, data_dir, method, path, body):
    place_order()
    before = (data_dir / "orders.json").read_bytes()
    response = client.request(method, path.format(order_id=999), json=body)
    assert response.status_code == 404 and response.json() == {"detail": "Order not found"}
    assert (data_dir / "orders.json").read_bytes() == before


@pytest.mark.parametrize("body", [
    {}, {"status": "placed"}, {"status": "delivered"}, {"status": "out_for_delivery"},
    {"status": "cancelled"}, {"status": "shipped"}, {"status": None}, {"status": 1},
    {"status": "preparing", "extra": True}, [],
])
def test_invalid_body_returns_422_without_writing(client, place_order, data_dir, body):
    order_id = place_order()["order_id"]
    before = (data_dir / "orders.json").read_bytes()
    response = client.post(f"/orders/{order_id}/status", json=body)
    assert response.status_code == 422 and isinstance(response.json()["detail"], list)
    assert (data_dir / "orders.json").read_bytes() == before


@pytest.mark.parametrize("query", [
    "status=shipped", "status=", "restaurant_id=0", "restaurant_id=-1", "restaurant_id=abc",
])
def test_invalid_filters_return_422(client, place_order, data_dir, query):
    place_order()
    before = (data_dir / "orders.json").read_bytes()
    assert client.get(f"/orders?{query}").status_code == 422
    assert (data_dir / "orders.json").read_bytes() == before


@pytest.mark.parametrize("order_id", ["0", "-1", "abc"])
@pytest.mark.parametrize("method,path,body", OPERATIONS[1:])
def test_invalid_path_ids_return_422(client, method, path, body, order_id):
    assert client.request(method, path.format(order_id=order_id), json=body).status_code == 422


@pytest.mark.parametrize("role,active,expected", [
    (None, True, 401), ("customer", True, 403), ("driver", True, 403),
    ("restaurant_owner", False, 403), ("admin", False, 403),
])
@pytest.mark.parametrize("invalid", [False, True])
def test_guards_precede_schema_validation(
    anonymous_client, make_account, place_order, data_dir, role, active, expected, invalid,
):
    order_id = place_order()["order_id"]
    headers = {} if role is None else make_account(role, active=active)[1]
    before = (data_dir / "orders.json").read_bytes()
    for method, path, body in OPERATIONS:
        url = path.format(order_id="abc" if invalid else order_id)
        if invalid and path == "/orders":
            url += "?status=shipped"
        if invalid and body is not None:
            body = {"status": "delivered", "extra": True}
        response = anonymous_client.request(method, url, headers=headers, json=body)
        assert response.status_code == expected
        assert response.json() == {"detail": "Invalid credentials" if expected == 401 else "Forbidden"}
    assert (data_dir / "orders.json").read_bytes() == before


def test_failed_order_write_returns_500_without_partial_transition(place_order, data_dir, manager_headers, monkeypatch):
    order_id = place_order()["order_id"]
    before = {path.name: path.read_bytes() for path in data_dir.iterdir()}

    def fail_replace(*_args, **_kwargs):
        raise OSError("injected write failure")

    monkeypatch.setattr(json_store.os, "replace", fail_replace)
    with TestClient(app, headers=manager_headers, raise_server_exceptions=False) as http:
        response = http.post(f"/orders/{order_id}/status", json={"status": "preparing"})
    assert response.status_code == 500 and response.text == "Internal Server Error"
    assert {path.name: path.read_bytes() for path in data_dir.iterdir()} == before


@pytest.mark.parametrize("content", ["{broken", "{}", '[{"order_id":1}]'])
def test_bad_storage_is_500_not_a_domain_error(place_order, data_dir, manager_headers, content):
    order_id = place_order()["order_id"]
    path = data_dir / "orders.json"
    path.write_text(content, encoding="utf-8")
    with TestClient(app, headers=manager_headers, raise_server_exceptions=False) as http:
        for method, url, body in OPERATIONS:
            response = http.request(method, url.format(order_id=order_id), json=body)
            assert response.status_code == 500 and response.text == "Internal Server Error"
    assert path.read_text(encoding="utf-8") == content


def test_openapi_contract_and_interactive_docs(client, place_order):
    assert client.get("/docs").status_code == 200
    spec = client.get("/openapi.json").json()
    for method, path, _ in OPERATIONS:
        operation = spec["paths"][path][method]
        assert operation["summary"] and operation["description"]
        assert operation["tags"] == ["Order management"]
        assert operation["security"] == [{"HTTPBearer": []}]
        expected_codes = {"200", "401", "403", "422", "500"}
        if "{order_id}" in path:
            expected_codes.add("404")
        if method == "post":
            expected_codes.add("409")
        assert set(operation["responses"]) == expected_codes
        for parameter in operation["parameters"]:
            assert parameter["description"] and parameter["schema"]["examples"]
        error_schema = operation["responses"]["422"]["content"]["application/json"]["schema"]
        assert error_schema["$ref"].endswith("/HTTPValidationError")
        example = operation["responses"]["200"]["content"]["application/json"]["example"]
        for record in example if isinstance(example, list) else [example]:
            Order.model_validate(record, strict=True)
        assert "text/plain" in operation["responses"]["500"]["content"]

    # Exercise both bodies shown by Swagger against a real checked-out order.
    order_id = place_order()["order_id"]
    operation = spec["paths"]["/orders/{order_id}/status"]["post"]
    examples = operation["requestBody"]["content"]["application/json"]["examples"]
    for name in ("startPreparing", "markReady"):
        body = examples[name]["value"]
        response = client.post(f"/orders/{order_id}/status", json=body)
        assert response.status_code == 200 and response.json()["status"] == body["status"]
