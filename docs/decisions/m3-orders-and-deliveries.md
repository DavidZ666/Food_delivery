# M3 orders and deliveries

Decisions for the order lifecycle and delivery work in Milestone 3. Later tasks
append their own sections.

## Order lifecycle

An order moves through `placed`, `preparing`, `ready_for_pickup`,
`out_for_delivery` and `delivered`, or ends early in `cancelled`. `delivered`
and `cancelled` are terminal: no transition leaves them.

| From | To | Allowed actors |
| --- | --- | --- |
| `placed` | `preparing` | management |
| `preparing` | `ready_for_pickup` | management |
| `ready_for_pickup` | `out_for_delivery` | delivery |
| `out_for_delivery` | `delivered` | delivery |
| `placed` | `cancelled` | customer, management |
| `preparing` | `cancelled` | management |

Every other pair of statuses, and every pair for any other actor, is rejected
with `InvalidOrderTransitionError` (409, `Cannot change order status from
<current> to <target>`). Each accepted move appends `{status, at}` to the
order's `status_history`. The first entry is always `placed` at `created_at`.
The last entry matches `status`, and timestamps never decrease. Timestamps are
compared as parsed times, because string order is wrong once fractional seconds
appear. Orders saved before M3 have no history. They are valid only while
`placed` and are returned with the single implied `placed` entry.

**Why one table.** The rules live in `TRANSITIONS` in
`app/services/order_lifecycle.py`, and nowhere else. The later restaurant,
customer and driver routes will call the same `can_transition` and
`transition_order` functions instead of repeating status checks. One table keeps them from drifting apart.
A test can also enumerate all 108 `(current, target, actor)` cases against it.
The frontend's `order-status.js` lists the same statuses for display only and
never decides whether a move is allowed.

**Why compare-and-set inside the storage lock.** `order_repo.update_order` reads
the stored record, calls the change function and writes the result inside one
`update_json` transaction, under the shared storage lock. `transition_order`
does the status check in that change function, so it always sees the status
that is about to be replaced. If the check ran before the transaction, a
restaurant moving `placed → preparing` and a customer cancelling the same
order could both pass the check and both write. The later write would silently
win. Inside the lock the second request sees the first one's result and gets a
409. Checkout snapshot fields (`SNAPSHOT_FIELDS`) are compared before writing,
so an update can change the status and history but never what the customer
bought. A change that raises, or a result that fails validation, writes nothing.
As with every JSON write, this relies on one application process
(see [the write decision](json-writes.md)).

[Lifecycle tests](../../tests/test_order_lifecycle.py) ·
[Checkout tests](../../tests/test_checkout.py)
