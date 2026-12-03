"""Delivery records, cross-order constraints and atomic order/delivery writes (#150)."""
import copy
import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.errors import ConflictError
from app.main import app
from app.repositories import json_store, order_repo
from app.schemas import timestamps
from app.schemas.delivery import Delivery, DeliveryRecord
from app.schemas.order import OrderRecord, UtcTimestamp, utc_timestamp
from app.services.order_lifecycle import apply_transition, transition_order
from app.services.order_service import to_public_order
from tests.test_order_repo import order


STAMP = "2026-12-01T00:00:00Z"


def delivery(identifier=1, status="pending"):
    states = {"pending": ["pending"], "assigned": ["pending", "assigned"],
              "picked_up": ["pending", "assigned", "picked_up"],
              "delivered": ["pending", "assigned", "picked_up", "delivered"],
              "cancelled": ["pending", "cancelled"]}[status]
    assigned = status in {"assigned", "picked_up", "delivered"}
    return {"delivery_id": identifier, "driver_id": 7 if assigned else None,
            "driver_name": "Driver at assignment" if assigned else None, "status": status,
            "status_history": [{"status": state, "at": STAMP} for state in states]}


def at_status(record, status):
    states = ["placed", "preparing", "ready_for_pickup", "out_for_delivery", "delivered"]
    path = ["placed", "cancelled"] if status == "cancelled" else states[:states.index(status) + 1]
    return {**record, "status": status,
            "status_history": [{"status": state, "at": record["created_at"]} for state in path]}


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("FOOD_DELIVERY_DATA_DIR", str(tmp_path))
    path = tmp_path / "orders.json"
    path.write_text("[]", encoding="utf-8")
    return path


def seed(path, *records):
    path.write_text(json.dumps(records), encoding="utf-8")


def ready(identifier=1, **extra):
    return at_status(order(order_id=identifier, **extra), "ready_for_pickup")


def require_ready(record):
    if record["status"] != "ready_for_pickup":
        raise ConflictError("Order must be ready")


def assign(record, current):
    current.update(driver_id=7, driver_name="Driver at assignment", status="assigned")
    current["status_history"].append({"status": "assigned", "at": utc_timestamp()})


def pickup(record, current):
    record.update(apply_transition(record, "out_for_delivery", "delivery"))
    current["status"] = "picked_up"
    current["status_history"].append({"status": "picked_up", "at": utc_timestamp()})


def complete(record, current):
    record.update(apply_transition(record, "delivered", "delivery"))
    current["status"] = "delivered"
    current["status_history"].append({"status": "delivered", "at": utc_timestamp()})


def test_timestamp_exports_and_independent_default_lists():
    assert UtcTimestamp is timestamps.UtcTimestamp and utc_timestamp is timestamps.utc_timestamp
    left, right = OrderRecord.model_validate(order()), OrderRecord.model_validate(order())
    left.deliveries.append(DeliveryRecord.model_validate(delivery()))
    assert right.deliveries == []


@pytest.mark.parametrize("status", ["pending", "assigned", "picked_up", "delivered", "cancelled"])
def test_delivery_schema_and_read_model(status):
    record = DeliveryRecord.model_validate(delivery(status=status), strict=True)
    read = Delivery.model_validate({**record.model_dump(), "order_id": 1, "restaurant_id": 1,
                                   "restaurant_name": None, "delivery_address": order()["delivery_address"]})
    assert read.status == status


@pytest.mark.parametrize("changes", [
    {"delivery_id": 0}, {"delivery_id": True}, {"extra": 1}, {"status": "unknown"},
    {"status_history": []}, {"status_history": [{"status": "assigned", "at": STAMP}]},
    {"status": "assigned"}, {"driver_id": 0}, {"driver_name": " "},
    {"status_history": [{"status": "pending", "at": "not a timestamp"}]},
    {"status_history": [{"status": "pending", "at": STAMP, "extra": True}]},
])
def test_delivery_schema_rejects_invalid_fields(changes):
    with pytest.raises(ValidationError):
        DeliveryRecord.model_validate({**delivery(), **changes}, strict=True)


@pytest.mark.parametrize("status", ["assigned", "picked_up", "delivered"])
@pytest.mark.parametrize("missing", ["driver_id", "driver_name"])
def test_driver_snapshot_required(status, missing):
    with pytest.raises(ValidationError):
        DeliveryRecord.model_validate({**delivery(status=status), missing: None}, strict=True)


def test_history_timestamp_order_uses_instants():
    record = delivery(status="assigned")
    record["status_history"] = [{"status": "pending", "at": "2026-12-01T00:00:00Z"},
                                {"status": "assigned", "at": "2026-12-01T00:00:00.1Z"}]
    DeliveryRecord.model_validate(record)
    record["status_history"][0]["at"], record["status_history"][1]["at"] = (
        record["status_history"][1]["at"], record["status_history"][0]["at"])
    with pytest.raises(ValidationError):
        DeliveryRecord.model_validate(record)


INVALID_STORAGE = ["duplicate_ids", "two_active", "pending_wrong_order", "assigned_wrong_order",
                   "picked_up_wrong_order", "out_without_pickup", "out_with_assigned",
                   "delivered_without_delivery", "delivered_latest_cancelled", "delivered_on_ready_order",
                   "delivered_on_cancelled_order", "stored_summary",
                   "empty_history", "bad_first_history", "bad_last_history", "missing_driver_id",
                   "missing_driver_name", "reversed_history"]


@pytest.mark.parametrize("fault", INVALID_STORAGE)
def test_inconsistent_storage_is_500_and_never_written(client, make_account, place_order, data_dir, fault):
    customer = make_account("customer")
    placed = place_order(customer=customer)
    path = data_dir / "orders.json"
    raw = json.loads(path.read_text(encoding="utf-8"))[0]
    record = at_status(raw, "ready_for_pickup")
    record["deliveries"] = [delivery()]
    records = [record]
    if fault == "duplicate_ids":
        records.append({**copy.deepcopy(record), "order_id": 999, "cart_consumption": None})
    elif fault == "two_active":
        record["deliveries"].append(delivery(2, "assigned"))
    elif fault in {"pending_wrong_order", "assigned_wrong_order", "picked_up_wrong_order"}:
        status = fault.removesuffix("_wrong_order")
        record["deliveries"] = [delivery(status=status)]
        if status != "picked_up":
            records[0] = at_status(record, "placed")
    elif fault == "out_without_pickup":
        records[0] = at_status({**record, "deliveries": []}, "out_for_delivery")
    elif fault == "out_with_assigned":
        records[0] = at_status({**record, "deliveries": [delivery(status="assigned")]}, "out_for_delivery")
    elif fault == "delivered_without_delivery":
        records[0] = at_status({**record, "deliveries": []}, "delivered")
    elif fault == "delivered_latest_cancelled":
        records[0] = at_status({**record, "deliveries": [delivery(2, "cancelled"), delivery(1, "delivered")]}, "delivered")
    elif fault == "delivered_on_ready_order":
        record["deliveries"] = [delivery(1, "delivered"), delivery(2)]
    elif fault == "delivered_on_cancelled_order":
        records[0] = at_status({**record, "deliveries": [delivery(status="delivered")]}, "cancelled")
    elif fault == "stored_summary":
        record["delivery"] = None
    else:
        current = delivery(status="assigned")
        record["deliveries"] = [current]
        if fault == "empty_history":
            current["status_history"] = []
        elif fault == "bad_first_history":
            current["status_history"][0]["status"] = "assigned"
        elif fault == "bad_last_history":
            current["status_history"][-1]["status"] = "pending"
        elif fault.startswith("missing_driver"):
            current[fault.removeprefix("missing_")] = None
        else:
            current["status_history"][0]["at"] = "2026-12-01T00:00:00.1Z"
    seed(path, *records)
    before = path.read_bytes()
    with TestClient(app, headers=customer[1], raise_server_exceptions=False) as http:
        response = http.get(f"/customers/{customer[0]}/orders")
    assert response.status_code == 500 and response.text == "Internal Server Error"
    with pytest.raises(ValueError):
        order_repo.create_delivery(placed["order_id"], require_ready)
    assert path.read_bytes() == before


def test_checkout_storage_and_legacy_api(client, make_account, place_order, data_dir):
    customer = make_account("customer")
    placed = place_order(customer=customer)
    assert placed["delivery"] is None
    path = data_dir / "orders.json"
    raw = json.loads(path.read_text(encoding="utf-8"))[0]
    assert "delivery" not in raw and "deliveries" not in raw
    before = path.read_bytes()
    response = client.get(f"/customers/{customer[0]}/orders/{placed['order_id']}", headers=customer[1])
    assert response.status_code == 200 and response.json() == placed
    assert path.read_bytes() == before


@pytest.mark.parametrize("latest_status", ["assigned", "cancelled"])
def test_customer_summary_uses_highest_id_not_array_position(client, make_account, place_order, data_dir, latest_status):
    customer = make_account("customer")
    placed = place_order(customer=customer)
    path = data_dir / "orders.json"
    raw = json.loads(path.read_text(encoding="utf-8"))[0]
    raw = at_status(raw, "ready_for_pickup")
    raw["deliveries"] = [delivery(10, latest_status), delivery(2, "cancelled")]
    seed(path, raw)
    response = client.get(f"/customers/{customer[0]}/orders/{placed['order_id']}", headers=customer[1])
    assert response.status_code == 200
    public = response.json()
    assert public["delivery"] == {"delivery_id": 10, "status": latest_status,
                                  "driver_name": "Driver at assignment" if latest_status == "assigned" else None}
    assert "deliveries" not in public and "cart_consumption" not in public
    assert len(order_repo.find_delivery(10)[0]["deliveries"]) == 2


def test_create_global_ids_and_read_only_lookup(store):
    seed(store, ready(1), ready(2))
    first_order, first = order_repo.create_delivery(1, require_ready)
    second_order, second = order_repo.create_delivery(2, require_ready)
    assert (first["delivery_id"], second["delivery_id"]) == (1, 2)
    assert first_order["deliveries"] == [first] and second_order["deliveries"] == [second]
    assert "delivery" not in first_order and "cart_consumption" not in first_order
    before = store.read_bytes()
    assert order_repo.find_delivery(1) == (first_order, first)
    assert order_repo.find_delivery(999) is None
    assert store.read_bytes() == before


def test_callbacks_and_unknown_ids_leave_storage_unchanged(store):
    seed(store, ready())
    before = store.read_bytes()
    def reject(record):
        record["items"][0]["name"] = "Changed"
        raise ConflictError("rejected")
    with pytest.raises(ConflictError):
        order_repo.create_delivery(1, reject)
    with pytest.raises(order_repo.OrderRecordNotFoundError, match="Order not found"):
        order_repo.create_delivery(999, require_ready)
    assert store.read_bytes() == before
    _, created = order_repo.create_delivery(1, require_ready)
    before = store.read_bytes()
    def fail(record, current):
        current["driver_name"] = "Changed"
        raise RuntimeError("rejected")
    with pytest.raises(RuntimeError):
        order_repo.update_delivery(created["delivery_id"], fail)
    with pytest.raises(order_repo.DeliveryRecordNotFoundError, match="Delivery not found"):
        order_repo.update_delivery(999, fail)
    assert store.read_bytes() == before


def test_duplicate_active_delivery_rejected_inside_transaction(store):
    seed(store, ready())
    order_repo.create_delivery(1, require_ready)
    before = store.read_bytes()
    with pytest.raises(ValueError, match="at most one"):
        order_repo.create_delivery(1, require_ready)
    assert store.read_bytes() == before


def test_order_and_delivery_progress_together_and_keep_snapshots(store):
    raw = ready(cart_consumption={"cart_id": 1, "generation": 0})
    seed(store, raw)
    _, created = order_repo.create_delivery(1, require_ready)
    identifier = created["delivery_id"]
    order_repo.update_delivery(identifier, assign)
    for change, order_status, delivery_status in [(pickup, "out_for_delivery", "picked_up"),
                                                 (complete, "delivered", "delivered")]:
        updated, current = order_repo.update_delivery(identifier, change)
        assert updated["status"] == order_status and current["status"] == delivery_status
        public = to_public_order(updated)
        assert public.delivery.delivery_id == identifier and public.delivery.status == delivery_status
        saved = json.loads(store.read_text(encoding="utf-8"))[0]
        for field in order_repo.SNAPSHOT_FIELDS:
            assert saved.get(field) == raw.get(field)
        assert "delivery" not in saved


def test_replacing_delivery_list_returns_the_new_object(store):
    seed(store, ready())
    _, created = order_repo.create_delivery(1, require_ready)
    def replace(record, current):
        replacement = copy.deepcopy(current)
        assign(record, replacement)
        record["deliveries"] = [replacement]
    updated, current = order_repo.update_delivery(created["delivery_id"], replace)
    assert current["status"] == "assigned" and updated["deliveries"] == [current]
    assert order_repo.find_delivery(current["delivery_id"])[1] == current


@pytest.mark.parametrize("fault", ["snapshot", "id", "status", "summary"])
def test_invalid_callback_result_never_writes(store, fault):
    seed(store, ready())
    _, created = order_repo.create_delivery(1, require_ready)
    before = store.read_bytes()
    def invalid(record, current):
        if fault == "snapshot":
            record["items"][0]["name"] = "changed"
        elif fault == "id":
            current["delivery_id"] = 999
        elif fault == "summary":
            record["delivery"] = None
        else:
            assign(record, current)
            current["status"] = "picked_up"
            current["status_history"].append({"status": "picked_up", "at": utc_timestamp()})
    with pytest.raises(ValueError):
        order_repo.update_delivery(created["delivery_id"], invalid)
    assert store.read_bytes() == before


def cancel(record, current):
    current["status"] = "cancelled"
    current["status_history"].append({"status": "cancelled", "at": utc_timestamp()})


@pytest.mark.parametrize("drop", ["update_delivery", "update_order", "renumber"])
def test_stored_deliveries_cannot_be_removed_so_ids_are_never_reused(store, drop):
    seed(store, ready())
    _, first = order_repo.create_delivery(1, require_ready)
    order_repo.update_delivery(first["delivery_id"], cancel)
    _, second = order_repo.create_delivery(1, require_ready)
    before = store.read_bytes()
    with pytest.raises(ValueError):
        if drop == "update_delivery":
            def keep_only_current(record, current):
                record["deliveries"] = [current]
            order_repo.update_delivery(second["delivery_id"], keep_only_current)
        elif drop == "update_order":
            order_repo.update_order(1, lambda record: {**record, "deliveries": []})
        else:
            def renumber(record):
                record["deliveries"][0]["delivery_id"] = 99
                return record
            order_repo.update_order(1, renumber)
    assert store.read_bytes() == before
    assert [d["delivery_id"] for d in order_repo.get_by_id(1)["deliveries"]] == [1, 2]


@pytest.mark.parametrize("operation", ["create", "update"])
def test_failed_replace_keeps_order_file_and_removes_temporary_file(store, monkeypatch, operation):
    seed(store, ready())
    if operation == "update":
        order_repo.create_delivery(1, require_ready)
    before = store.read_bytes()
    def fail(*args):
        raise OSError("write failure")
    monkeypatch.setattr(json_store.os, "replace", fail)
    with pytest.raises(OSError):
        if operation == "create":
            order_repo.create_delivery(1, require_ready)
        else:
            order_repo.update_delivery(1, assign)
    assert store.read_bytes() == before
    assert list(store.parent.iterdir()) == [store]


def test_concurrent_creation_allocates_unique_ids_across_orders(store):
    seed(store, *[ready(identifier) for identifier in range(1, 9)])
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda identifier: order_repo.create_delivery(identifier, require_ready), range(1, 9)))
    assert sorted(current["delivery_id"] for _, current in results) == list(range(1, 9))
    assert len(order_repo.list_all()) == 8


def test_order_only_progression_cannot_bypass_delivery_consistency(store):
    seed(store, ready())
    before = store.read_bytes()
    with pytest.raises(ValueError):
        transition_order(1, "out_for_delivery", "delivery")
    assert store.read_bytes() == before


def test_concurrent_creation_on_one_order_allows_only_one_active_delivery(store):
    seed(store, ready())
    def attempt(_):
        try:
            return order_repo.create_delivery(1, require_ready)[1]["delivery_id"]
        except ValueError:
            return None
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(attempt, range(4)))
    assert results.count(1) == 1 and results.count(None) == 3
    assert len(order_repo.get_by_id(1)["deliveries"]) == 1
