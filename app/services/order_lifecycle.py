"""Order lifecycle (#140): the single table of allowed status changes and who may make them."""
from typing import Literal

from app.core.errors import ConflictError
from app.repositories import order_repo
from app.schemas.order import Order, utc_timestamp
from app.services.order_snapshot import to_public_order


Actor = Literal["customer", "management", "delivery"]

# Every allowed (current, target) move. Anything absent, including every move out
# of a terminal status, is rejected for every actor.
TRANSITIONS: dict[tuple[str, str], frozenset[Actor]] = {
    ("placed", "preparing"): frozenset({"management"}),
    ("preparing", "ready_for_pickup"): frozenset({"management"}),
    ("ready_for_pickup", "out_for_delivery"): frozenset({"delivery"}),
    ("out_for_delivery", "delivered"): frozenset({"delivery"}),
    ("placed", "cancelled"): frozenset({"customer", "management"}),
    ("preparing", "cancelled"): frozenset({"management"}),
}


class InvalidOrderTransitionError(ConflictError):
    def __init__(self, current: str, target: str):
        super().__init__(f"Cannot change order status from {current} to {target}")
        self.current = current
        self.target = target


def can_transition(current: str, target: str, actor: Actor) -> bool:
    return actor in TRANSITIONS.get((current, target), frozenset())


def apply_transition(record: dict, target: str, actor: Actor, *, now: str | None = None) -> dict:
    """Return a shallow copy of record moved to target with a new history entry.

    Pure: the input is not modified. Keys other than status and status_history keep
    their identity. Raises InvalidOrderTransitionError if the move is not allowed.
    """
    current = record["status"]
    if not can_transition(current, target, actor):
        raise InvalidOrderTransitionError(current, target)
    # Orders saved before M3 have no history; it implicitly starts at checkout.
    history = record.get("status_history") or [{"status": "placed", "at": record["created_at"]}]
    entry = {"status": target, "at": utc_timestamp() if now is None else now}
    return {**record, "status": target, "status_history": [*history, entry]}


def transition_order(order_id: int, target: str, actor: Actor) -> Order:
    """Move a stored order to target, checking the current status inside the storage transaction."""
    updated = order_repo.update_order(order_id, lambda record: apply_transition(record, target, actor))
    return to_public_order(updated)
