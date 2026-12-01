"""Order lifecycle: status history, atomic order updates and the transition table (#140)."""
import json

import pytest

from app.core.errors import NotFoundError
from app.repositories import order_repo
from tests.test_order_repo import CREATED_AT, order, with_history


LATER = "2026-11-04T18:45:00Z"


@pytest.fixture
def storage(tmp_path, monkeypatch):
    path = tmp_path / "orders.json"
    path.write_text("[]", encoding="utf-8")
    monkeypatch.setenv("FOOD_DELIVERY_DATA_DIR", str(tmp_path))
    return path


def stored(path):
    return json.loads(path.read_text(encoding="utf-8"))


def seed(path, *records):
    path.write_text(json.dumps(list(records), indent=2), encoding="utf-8")


def to_preparing(record):
    record["status"] = "preparing"
    history = record.get("status_history") or [{"status": "placed", "at": record["created_at"]}]
    record["status_history"] = [*history, {"status": "preparing", "at": LATER}]
    return record


# update_order

def test_update_order_persists_a_valid_change(storage):
    receipt = {"cart_id": 3, "generation": 0}
    other = order(order_id=2, customer_id=2)
    seed(storage, {**with_history(order()), "cart_consumption": receipt}, other)

    updated = order_repo.update_order(1, to_preparing)

    expected = {**order(), "status": "preparing", "status_history": [
        {"status": "placed", "at": CREATED_AT}, {"status": "preparing", "at": LATER}]}
    assert updated == expected
    assert stored(storage) == [{**expected, "cart_consumption": receipt}, other]
    assert order_repo.get_by_id(1) == expected


def test_update_order_keeps_extra_metadata(storage):
    seed(storage, {**order(), "metadata": {"source": "seed"}})

    updated = order_repo.update_order(1, to_preparing)

    assert updated["metadata"] == {"source": "seed"}
    assert stored(storage)[0]["metadata"] == {"source": "seed"}


def test_change_receives_a_deep_copy_so_nested_edits_are_detected(storage):
    seed(storage, order())
    before = storage.read_bytes()

    def rename_item_in_place(record):
        record["items"][0]["name"] = "Renamed"
        return to_preparing(record)

    with pytest.raises(ValueError, match="immutable"):
        order_repo.update_order(1, rename_item_in_place)

    assert storage.read_bytes() == before


def test_unknown_order_is_not_found_without_writing(storage):
    seed(storage, order())
    before = storage.read_bytes()

    with pytest.raises(order_repo.OrderRecordNotFoundError, match="Order not found") as caught:
        order_repo.update_order(99, to_preparing)

    assert isinstance(caught.value, NotFoundError)
    assert storage.read_bytes() == before


@pytest.mark.parametrize("field,value", [
    ("order_id", 7), ("customer_id", 2), ("restaurant_id", 2), ("restaurant_name", "Renamed"),
    ("delivery_address", {"address": "2 Main St", "city": "Kelowna", "province": "BC",
                          "postal_code": "V1V 1V1"}),
    ("items", []), ("subtotal", 1.0), ("total", 1.0), ("created_at", LATER),
    ("cart_consumption", {"cart_id": 9, "generation": 1}),
])
def test_snapshot_fields_are_immutable(storage, field, value):
    seed(storage, {**order(), "restaurant_name": "Testaurant", "cart_consumption": {"cart_id": 3, "generation": 0}})
    before = storage.read_bytes()

    with pytest.raises(ValueError, match="Order snapshot fields are immutable"):
        order_repo.update_order(1, lambda record: {**to_preparing(record), field: value})

    assert storage.read_bytes() == before


@pytest.mark.parametrize("field", ["restaurant_name", "cart_consumption"])
def test_absent_snapshot_fields_cannot_be_added(storage, field):
    seed(storage, order())
    before = storage.read_bytes()

    with pytest.raises(ValueError, match="immutable"):
        order_repo.update_order(1, lambda record: {**record, field: None})

    assert storage.read_bytes() == before


def test_a_raising_change_leaves_the_file_byte_for_byte_unchanged(storage):
    seed(storage, order(), order(order_id=2))
    before = storage.read_bytes()

    def change(record):
        to_preparing(record)
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError, match="boom"):
        order_repo.update_order(1, change)

    assert storage.read_bytes() == before


def test_an_invalid_result_is_rejected_without_writing(storage):
    seed(storage, order())
    before = storage.read_bytes()

    with pytest.raises(ValueError):
        order_repo.update_order(1, lambda record: {**record, "status": "preparing"})

    assert storage.read_bytes() == before
