"""Smoke tests for the shared M3 account and order factories."""


def test_make_account_creates_distinct_accounts_and_working_headers(make_account, anonymous_client):
    account_id, headers = make_account("admin", name="Test Admin")
    inactive_id, inactive_headers = make_account("admin", active=False)

    profile = anonymous_client.get(f"/customers/{account_id}", headers=headers)
    assert profile.status_code == 200
    account = profile.json()
    assert (account["id"], account["name"], account["role"]) == (account_id, "Test Admin", "admin")

    login = anonymous_client.post(
        "/auth/login", json={"email": account["email"], "password": "m3-test-password"},
    )
    assert login.status_code == 200
    assert login.json()["customer"]["id"] == account_id

    assert inactive_id != account_id
    denied = anonymous_client.get(f"/customers/{inactive_id}", headers=inactive_headers)
    assert denied.status_code == 403


def test_place_order_creates_a_placed_order_for_a_new_customer(place_order):
    order = place_order()
    next_order = place_order()

    assert order["status"] == next_order["status"] == "placed"
    assert order["customer_id"] != next_order["customer_id"]
    assert order["order_id"] != next_order["order_id"]
    assert order["restaurant_id"] == 101
    assert order["total"] == 10.0
    assert [(item["name"], item["quantity"]) for item in order["items"]] == [("Taco", 2)]


def test_place_order_reuses_customer_and_preserves_orders(place_order, make_account, anonymous_client):
    customer = make_account("customer")
    customer_id, headers = customer
    first = place_order((("Sandwich", 6.0, 1), ("Fries", 2.0, 3)), 102, customer)
    second = place_order(customer=customer)

    assert first["customer_id"] == second["customer_id"] == customer_id
    assert first["order_id"] != second["order_id"]
    assert first["restaurant_id"] == 102
    assert first["total"] == 12.0
    assert [(item["name"], item["quantity"]) for item in first["items"]] == [
        ("Sandwich", 1), ("Fries", 3),
    ]

    history = anonymous_client.get(f"/customers/{customer_id}/orders", headers=headers)
    assert history.status_code == 200
    assert {order["order_id"]: order for order in history.json()} == {
        first["order_id"]: first,
        second["order_id"]: second,
    }
