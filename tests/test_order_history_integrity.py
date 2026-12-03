"""Checkout snapshots survive changes to the referenced live records (#147)."""
import json

import pytest

from app.repositories import order_repo


@pytest.mark.parametrize("change", [
    "menu_price", "menu_delete", "restaurant_name", "customer_address", "customer_deactivate",
])
def test_live_changes_preserve_the_entire_order(client, make_account, place_order, data_dir, change):
    customer_id, customer_headers = make_account("customer")
    _, admin_headers = make_account("admin")
    order = place_order(customer=(customer_id, customer_headers))
    url = f"/customers/{customer_id}/orders/{order['order_id']}"
    response = client.get(url, headers=customer_headers)
    assert response.status_code == 200
    before = response.json()
    assert before == order
    assert before["restaurant_name"] == "Testaurant"
    order_bytes = (data_dir / "orders.json").read_bytes()
    menu_url = f"/restaurants/101/menu/{order['items'][0]['product_id']}"

    if change == "menu_price":
        changed = client.patch(menu_url, json={"price": 99.0})
        assert changed.status_code == 200 and changed.json()["price"] == 99.0
    elif change == "menu_delete":
        assert client.delete(menu_url).status_code == 204
        assert client.get(menu_url).status_code == 404
    elif change == "restaurant_name":
        changed = client.patch("/restaurants/101", json={"name": "Renamed restaurant"})
        assert changed.status_code == 200 and changed.json()["name"] == "Renamed restaurant"
    elif change == "customer_address":
        address = {**before["delivery_address"], "address": "99 New St", "city": "Vancouver"}
        changed = client.patch(f"/customers/{customer_id}", headers=customer_headers,
                               json={"delivery_address": address})
        assert changed.status_code == 200 and changed.json()["delivery_address"] == address
    else:
        changed = client.post(f"/customers/{customer_id}/deactivate", headers=customer_headers)
        assert changed.status_code == 200 and changed.json()["is_active"] is False
        assert client.get(url, headers=customer_headers).status_code == 403

    read_headers = admin_headers if change == "customer_deactivate" else customer_headers
    after = client.get(url, headers=read_headers)
    assert after.status_code == 200 and after.json() == before
    assert client.get(f"/customers/{customer_id}/orders", headers=read_headers).json() == [before]
    assert (data_dir / "orders.json").read_bytes() == order_bytes


def test_legacy_order_returns_null_without_backfilling_current_name(client, make_account, place_order, data_dir):
    customer = make_account("customer")
    order = place_order(customer=customer)
    path = data_dir / "orders.json"
    records = json.loads(path.read_text(encoding="utf-8"))
    records[0].pop("restaurant_name", None)
    path.write_text(json.dumps(records), encoding="utf-8")
    before = path.read_bytes()
    assert client.patch("/restaurants/101", json={"name": "New name"}).status_code == 200

    expected = {**order, "restaurant_name": None}
    response = client.get(f"/customers/{customer[0]}/orders/{order['order_id']}", headers=customer[1])
    assert response.status_code == 200 and response.json() == expected
    assert client.get(f"/customers/{customer[0]}/orders", headers=customer[1]).json() == [expected]
    assert path.read_bytes() == before


def test_each_checkout_captures_the_restaurant_name_at_that_time(client, make_account, place_order):
    customer = make_account("customer")
    first = place_order(customer=customer)
    renamed = client.patch("/restaurants/101", json={"name": "New restaurant name"})
    assert renamed.status_code == 200
    second = place_order(customer=customer)

    assert first["restaurant_name"] == "Testaurant"
    assert second["restaurant_name"] == "New restaurant name"
    assert order_repo.get_by_id(first["order_id"])["restaurant_name"] == "Testaurant"
    assert order_repo.get_by_id(second["order_id"])["restaurant_name"] == "New restaurant name"


def test_openapi_describes_nullable_historical_restaurant_name(client):
    schema = client.get("/openapi.json").json()["components"]["schemas"]["Order"]
    name = schema["properties"]["restaurant_name"]
    assert {item["type"] for item in name["anyOf"]} == {"string", "null"}
    assert "restaurant_name" not in schema["required"]
    assert "checkout" in name["description"].lower()
