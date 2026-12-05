"""Demonstration data and accounts for every role (#171)."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from typing import get_args

import pytest
from fastapi.testclient import TestClient
from pydantic import TypeAdapter

from app.core import customer_auth
from app.main import app
from app.repositories import cart_repo, customer_repo, order_repo, product_repo, restaurant_repo
from app.schemas.customer import Role
from app.schemas.order import OrderStatus
from app.schemas.restaurant import RestaurantRead
from scripts import seed_demo


ROOT = Path(__file__).resolve().parents[1]
COMMITTED = ROOT / "data"
FILES = (*seed_demo.COLLECTIONS, "product_ids.json")
EXPECTED_ACCOUNTS = {
    "customer@bytebites.demo": "customer",
    "customer2@bytebites.demo": "customer",
    "owner@bytebites.demo": "restaurant_owner",
    "admin@bytebites.demo": "admin",
    "driver@bytebites.demo": "driver",
    "driver2@bytebites.demo": "driver",
}


@pytest.fixture(scope="module")
def seeded(tmp_path_factory):
    """Run the documented command on an empty temporary folder."""
    output = tmp_path_factory.mktemp("seed") / "data"
    result = subprocess.run(
        [sys.executable, "-m", "scripts.seed_demo", "--output", str(output)],
        cwd=ROOT, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True, text=True, encoding="utf-8", check=False,
    )
    assert result.returncode == 0, result.stderr
    return output


@pytest.fixture
def use_data(monkeypatch, tmp_path):
    """Serve a data folder; a private copy unless the caller only reads."""
    monkeypatch.setattr(customer_auth, "_sessions", {})

    def point_at(directory: Path, copy: bool = True) -> TestClient:
        if copy:
            directory = Path(shutil.copytree(directory, tmp_path / "served"))
        monkeypatch.setenv("FOOD_DELIVERY_DATA_DIR", str(directory))
        return TestClient(app)

    return point_at


def sign_in(client: TestClient, email: str) -> dict:
    response = client.post("/auth/login", json={"email": email, "password": seed_demo.DEMO_PASSWORD})
    assert response.status_code == 200, (email, response.text)
    return response.json()


def auth(login: dict) -> dict:
    return {"Authorization": f"Bearer {login['access_token']}"}


def load_through_repositories(directory: Path, monkeypatch) -> None:
    """Read every file the way the app does; strict validation raises on bad records."""
    monkeypatch.setenv("FOOD_DELIVERY_DATA_DIR", str(directory))
    TypeAdapter(list[RestaurantRead]).validate_python(restaurant_repo.list_all(), strict=True)
    products = product_repo.list_all()
    product_repo._validate_records(products)
    customer_repo.list_all()
    cart_repo.list_all()
    order_repo.list_all()
    sequence = json.loads((directory / "product_ids.json").read_text(encoding="utf-8"))
    assert sequence["last_product_id"] >= max(product["product_id"] for product in products)


def comparable(directory: Path) -> dict:
    """File contents without the values that differ on every run (hashes, timestamps)."""
    def strip(value):
        if isinstance(value, dict):
            return {key: strip(item) for key, item in value.items()
                    if key not in {"password_hash", "created_at", "at"}}
        if isinstance(value, list):
            return [strip(item) for item in value]
        return value

    return {name: strip(json.loads((directory / name).read_text(encoding="utf-8"))) for name in FILES}


def test_every_demo_account_signs_in_with_its_role(seeded, use_data):
    client = use_data(seeded)
    for email, role in EXPECTED_ACCOUNTS.items():
        account = sign_in(client, email)["customer"]
        assert (account["email"], account["role"], account["is_active"]) == (email, role, True)
    assert set(EXPECTED_ACCOUNTS.values()) == set(get_args(Role))


def test_seeded_orders_cover_every_demonstrated_status(seeded, use_data):
    client = use_data(seeded)
    customer = sign_in(client, "customer2@bytebites.demo")
    orders = client.get(f"/customers/{customer['customer']['id']}/orders", headers=auth(customer)).json()
    assert sorted(order["status"] for order in orders) == sorted(
        ["delivered", "cancelled", "preparing", "ready_for_pickup", "placed"])
    delivered = next(order for order in orders if order["status"] == "delivered")
    assert [entry["status"] for entry in delivered["status_history"]] == [
        "placed", "preparing", "ready_for_pickup", "out_for_delivery", "delivered"]

    fresh = sign_in(client, "customer@bytebites.demo")
    assert client.get(f"/customers/{fresh['customer']['id']}/orders", headers=auth(fresh)).json() == []

    admin = auth(sign_in(client, "admin@bytebites.demo"))
    ready = client.get("/orders?status=ready_for_pickup", headers=admin).json()
    assert len(ready) == 1
    # The ready order has no delivery yet, so dispatch can be demonstrated live.
    assert client.post(f"/orders/{ready[0]['order_id']}/deliveries", headers=admin).status_code == 201
    assert [driver["name"] for driver in client.get("/drivers", headers=admin).json()] == [
        "Dana Driver", "Drew Driver"]


def test_reports_on_seed_data_are_not_empty(seeded, use_data):
    client = use_data(seeded)
    admin = auth(sign_in(client, "admin@bytebites.demo"))
    revenue = client.get("/reports/revenue-by-restaurant", headers=admin).json()
    assert [(row["restaurant_name"], row["delivered_orders"], row["revenue"]) for row in revenue] == [
        ("McDonalds", 1, 17.47)]
    assert client.get("/reports/top-menu-items", headers=admin).json()
    counts = {row["status"]: row["count"] for row in
              client.get("/reports/order-status-counts", headers=admin).json()}
    assert counts == {status: (0 if status == "out_for_delivery" else 1) for status in get_args(OrderStatus)}


def test_catalog_keeps_existing_items_and_has_an_unavailable_one(seeded, use_data):
    client = use_data(seeded)
    restaurants = client.get("/restaurants").json()
    assert [(r["id"], r["name"]) for r in restaurants] == [
        (1, "McDonalds"), (2, "KFC"), (3, "Lakeside Pizza Co.")]
    menu = [item for r in restaurants for item in client.get(f"/restaurants/{r['id']}/menu").json()]
    assert [(item["product_id"], item["name"], item["price"]) for item in menu[:4]] == [
        (1, "Big Mac", 6.99), (2, "Medium Fries", 3.49), (3, "Fried Chicken Bucket", 12.99),
        (4, "Macaroni Salad", 3.49)]
    assert [item["name"] for item in menu if not item["is_available"]] == ["Truffle Mushroom Pizza"]


def test_seed_refuses_to_replace_accounts_or_orders_without_force(seeded, tmp_path, capsys):
    output = tmp_path / "data"
    output.mkdir()
    (output / "orders.json").write_text("[]", encoding="utf-8")
    (output / "customers.json").write_text('[{"id": 1}]', encoding="utf-8")
    assert seed_demo.main(["--output", str(output)]) == 1
    assert "use --force" in capsys.readouterr().err
    assert (output / "customers.json").read_text(encoding="utf-8") == '[{"id": 1}]'
    assert not (output / "restaurants.json").exists()

    assert seed_demo.main(["--output", str(output), "--force"]) == 0
    assert comparable(output) == comparable(seeded)


def test_seed_restores_the_data_dir_setting(tmp_path, monkeypatch):
    monkeypatch.setenv("FOOD_DELIVERY_DATA_DIR", "/elsewhere")
    seed_demo.seed(tmp_path / "data")
    assert os.environ["FOOD_DELIVERY_DATA_DIR"] == "/elsewhere"


def test_committed_data_passes_storage_validation(monkeypatch):
    load_through_repositories(COMMITTED, monkeypatch)


def test_committed_data_matches_the_seed_script(seeded, monkeypatch):
    load_through_repositories(seeded, monkeypatch)
    assert comparable(COMMITTED) == comparable(seeded)


def test_every_committed_demo_account_signs_in(use_data):
    before = {name: (COMMITTED / name).read_bytes() for name in FILES}
    client = use_data(COMMITTED, copy=False)
    for email, role in EXPECTED_ACCOUNTS.items():
        assert sign_in(client, email)["customer"]["role"] == role
    assert {name: (COMMITTED / name).read_bytes() for name in FILES} == before
