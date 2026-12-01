import json
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core import customer_auth
from app.main import app
from app.repositories import customer_repo

SAMPLE_RESTAURANTS = [
    {
        "id": 101,
        "name": "Testaurant",
        "cuisine": "Mexican",
        "location": {
            "address": "1 Test St",
            "city": "Kelowna",
            "province": "BC",
            "postal_code": "V1V 1V1"
        },
        "description": "Test description",
        "logo_url": "https://example.com/logo.png",
        "hours": {
            "monday": "09:00-21:00",
            "tuesday": "09:00-21:00",
            "wednesday": "09:00-21:00",
            "thursday": "09:00-21:00",
            "friday": "09:00-22:00",
            "saturday": "10:00-22:00",
            "sunday": None
        }
    },
    {
        "id": 102,
        "name": "McTest",
        "cuisine": "Fast Food",
        "location": {
            "address": "2 Test St",
            "city": "Kelowna",
            "province": "BC",
            "postal_code": "V1V 1V2",
        }
    }
]


ACCOUNT_PASSWORD = "m3-test-password"
MANAGER_PASSWORD = "manager-test-password"
MANAGER = {
    "id": 1, "name": "Manager", "email": "manager@example.com", "phone": "250-555-0100",
    "delivery_address": {
        "address": "1 Main St", "city": "Kelowna", "province": "BC", "postal_code": "V1V 1V1",
    },
    "password_hash": customer_auth.hash_password(MANAGER_PASSWORD),
    "role": "restaurant_owner", "is_active": True,
}


@pytest.fixture
def manager_headers(monkeypatch):
    """Bearer header for the seeded restaurant owner, with isolated sessions."""
    monkeypatch.setattr(customer_auth, "_sessions", {})
    return {"Authorization": f"Bearer {customer_auth.issue_token(MANAGER['id'])}"}


@pytest.fixture
def data_dir(tmp_path, monkeypatch, manager_headers):
    """Point the app at a temporary data folder with sample restaurants and a manager."""
    (tmp_path / "restaurants.json").write_text(json.dumps(SAMPLE_RESTAURANTS), encoding="utf-8")
    (tmp_path / "customers.json").write_text(json.dumps([MANAGER]), encoding="utf-8")
    monkeypatch.setenv("FOOD_DELIVERY_DATA_DIR", str(tmp_path))
    return tmp_path


@pytest.fixture
def client(data_dir, manager_headers):
    """Client authorized for restaurant/menu writes (#78)."""
    return TestClient(app, headers=manager_headers)


@pytest.fixture
def anonymous_client(data_dir):
    return TestClient(app)


@pytest.fixture
def make_account(data_dir):
    """Create an account with the requested role and return its ID and bearer headers."""
    def create(role, *, active=True, name=None):
        account = customer_repo.create({
            "name": name if name is not None else f"M3 {role.replace('_', ' ').title()}",
            "email": f"m3-{uuid4().hex}@example.com",
            "phone": MANAGER["phone"],
            "delivery_address": MANAGER["delivery_address"],
            "password_hash": customer_auth.hash_password(ACCOUNT_PASSWORD),
            "role": role,
            "is_active": active,
        })
        account_id = account["id"]
        return account_id, {"Authorization": f"Bearer {customer_auth.issue_token(account_id)}"}

    return create


@pytest.fixture
def place_order(client, make_account, data_dir):
    """Place an order via checkout using (name, price, quantity) triples."""
    def place(items=(("Taco", 5.0, 2),), restaurant_id=101, customer=None):
        for name in ("products.json", "carts.json", "orders.json"):
            path = data_dir / name
            if not path.exists():
                path.write_text("[]", encoding="utf-8")

        customer_id, headers = make_account("customer") if customer is None else customer
        customer_path = f"/customers/{customer_id}"
        cart_path = f"{customer_path}/cart"
        cart = client.post(cart_path, headers=headers)
        assert cart.status_code in (200, 201), cart.text

        for name, price, quantity in items:
            product = client.post(
                f"/restaurants/{restaurant_id}/menu",
                json={"name": name, "category": "Main", "price": price},
            )
            assert product.status_code == 201, product.text
            item = client.post(
                f"{cart_path}/items", headers=headers,
                json={"product_id": product.json()["product_id"], "quantity": quantity},
            )
            assert item.status_code == 200, item.text

        order = client.post(f"{customer_path}/checkout", headers=headers)
        assert order.status_code == 201, order.text
        return order.json()

    return place
