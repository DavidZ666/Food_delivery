"""Order lifecycle: status history, atomic order updates and the transition table (#140)."""
import copy
import json
from itertools import product
from threading import Barrier, Thread
from typing import get_args

import pytest

from app.core.errors import ConflictError, NotFoundError
from app.repositories import order_repo
from app.schemas.order import TERMINAL_ORDER_STATUSES, Order, OrderStatus
from app.services import order_lifecycle
from app.services.order_lifecycle import (
    TRANSITIONS, Actor, InvalidOrderTransitionError, apply_transition, can_transition, transition_order,
)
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


# Transition table

STATUSES = get_args(OrderStatus)
ACTORS = get_args(Actor)
ALLOWED = {
    ("placed", "preparing", "management"),
    ("preparing", "ready_for_pickup", "management"),
    ("ready_for_pickup", "out_for_delivery", "delivery"),
    ("out_for_delivery", "delivered", "delivery"),
    ("placed", "cancelled", "customer"),
    ("placed", "cancelled", "management"),
    ("preparing", "cancelled", "management"),
}
# The path an order takes to reach each status, so every status can be a starting point.
PATH_TO = {
    "placed": [],
    "preparing": [("preparing", "management")],
    "ready_for_pickup": [("preparing", "management"), ("ready_for_pickup", "management")],
    "out_for_delivery": [("preparing", "management"), ("ready_for_pickup", "management"),
                         ("out_for_delivery", "delivery")],
    "delivered": [("preparing", "management"), ("ready_for_pickup", "management"),
                  ("out_for_delivery", "delivery"), ("delivered", "delivery")],
    "cancelled": [("cancelled", "customer")],
}


def record_in(status):
    record = with_history(order())
    for minute, (target, actor) in enumerate(PATH_TO[status], start=1):
        record = apply_transition(record, target, actor, now=f"2026-11-04T18:{30 + minute}:00Z")
    assert record["status"] == status
    return record


def test_matrix_covers_every_status_pair_and_actor():
    assert len(STATUSES) == 6 and len(ACTORS) == 3
    assert len(list(product(STATUSES, STATUSES, ACTORS))) == 108
    assert {(current, target, actor) for (current, target), actors in TRANSITIONS.items()
            for actor in actors} == ALLOWED


@pytest.mark.parametrize("current,target,actor", list(product(STATUSES, STATUSES, ACTORS)))
def test_transition_matrix(current, target, actor):
    allowed = (current, target, actor) in ALLOWED
    assert can_transition(current, target, actor) is allowed
    record = record_in(current)
    if allowed:
        moved = apply_transition(record, target, actor, now="2026-11-04T19:00:00Z")
        assert moved["status"] == target
        Order.model_validate(moved, strict=True)
    else:
        with pytest.raises(InvalidOrderTransitionError) as caught:
            apply_transition(record, target, actor)
        assert caught.value.detail == f"Cannot change order status from {current} to {target}"
        assert isinstance(caught.value, ConflictError)


@pytest.mark.parametrize("terminal", sorted(TERMINAL_ORDER_STATUSES))
def test_terminal_statuses_accept_no_transition(terminal):
    assert TERMINAL_ORDER_STATUSES == {"delivered", "cancelled"}
    assert not any(can_transition(terminal, target, actor) for target in STATUSES for actor in ACTORS)
    assert not any(current == terminal for current, _ in TRANSITIONS)


def test_unknown_statuses_and_actors_are_rejected():
    assert not can_transition("placed", "lost", "management")
    assert not can_transition("lost", "cancelled", "customer")
    assert not can_transition("placed", "preparing", "admin")


# apply_transition

def test_apply_transition_appends_history_without_mutating_the_input():
    record = {**with_history(order()), "deliveries": [{"delivery_id": 1}]}
    original = copy.deepcopy(record)

    moved = apply_transition(record, "preparing", "management", now=LATER)

    assert record == original
    assert moved == {**original, "status": "preparing", "status_history": [
        {"status": "placed", "at": CREATED_AT}, {"status": "preparing", "at": LATER}]}
    assert moved is not record and moved["status_history"] is not record["status_history"]
    assert moved["deliveries"] is record["deliveries"]  # shallow copy on purpose
    assert moved["items"] is record["items"]


def test_apply_transition_defaults_to_the_current_time(monkeypatch):
    monkeypatch.setattr(order_lifecycle, "utc_timestamp", lambda: LATER)
    moved = apply_transition(with_history(order()), "cancelled", "customer")
    assert moved["status_history"][-1] == {"status": "cancelled", "at": LATER}


def test_legacy_record_history_starts_from_checkout():
    legacy = order()
    assert "status_history" not in legacy

    moved = apply_transition(legacy, "preparing", "management", now=LATER)

    assert moved["status_history"] == [{"status": "placed", "at": CREATED_AT},
                                       {"status": "preparing", "at": LATER}]
    assert "status_history" not in legacy


def test_full_lifecycle_produces_a_valid_history():
    record = record_in("delivered")
    assert [change["status"] for change in record["status_history"]] == [
        "placed", "preparing", "ready_for_pickup", "out_for_delivery", "delivered"]
    assert Order.model_validate(record, strict=True).status == "delivered"


# transition_order

@pytest.mark.parametrize("name_snapshot", [{}, {"restaurant_name": "Testaurant"}])
def test_transition_order_persists_and_returns_the_public_order(storage, name_snapshot):
    receipt = {"cart_id": 3, "generation": 0}
    seed(storage, {**order(), **name_snapshot, "cart_consumption": receipt})

    moved = transition_order(1, "preparing", "management")

    assert isinstance(moved, Order)
    assert moved.status == "preparing"
    assert [change.status for change in moved.status_history] == ["placed", "preparing"]
    assert moved.restaurant_name == name_snapshot.get("restaurant_name")
    assert moved.delivery is None
    # Legacy storage stays absent; only the public model supplies null (#147).
    # The delivery summary is derived and never stored (#150).
    expected = {**moved.model_dump(exclude={"restaurant_name", "delivery"}), **name_snapshot, "cart_consumption": receipt}
    assert stored(storage) == [expected]


def test_transition_order_rejects_disallowed_moves_without_writing(storage):
    seed(storage, order())
    before = storage.read_bytes()

    with pytest.raises(InvalidOrderTransitionError, match="from placed to delivered"):
        transition_order(1, "delivered", "delivery")
    with pytest.raises(InvalidOrderTransitionError):
        transition_order(1, "preparing", "customer")
    with pytest.raises(order_repo.OrderRecordNotFoundError):
        transition_order(2, "preparing", "management")

    assert storage.read_bytes() == before


def test_concurrent_conflicting_transitions_exactly_one_succeeds(storage):
    seed(storage, order())
    barrier = Barrier(2)
    results = {}

    def attempt(target, actor):
        barrier.wait()
        try:
            results[target] = transition_order(1, target, actor).status
        except InvalidOrderTransitionError as error:
            results[target] = error

    threads = [Thread(target=attempt, args=("preparing", "management")),
               Thread(target=attempt, args=("cancelled", "customer"))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)

    winners = [target for target, result in results.items() if result == target]
    losers = [result for result in results.values() if isinstance(result, InvalidOrderTransitionError)]
    assert len(results) == 2 and len(winners) == 1 and len(losers) == 1
    assert losers[0].current == winners[0]
    [saved] = stored(storage)
    assert saved["status"] == winners[0]
    assert saved["status_history"] == [{"status": "placed", "at": CREATED_AT},
                                       {"status": winners[0], "at": saved["status_history"][1]["at"]}]
