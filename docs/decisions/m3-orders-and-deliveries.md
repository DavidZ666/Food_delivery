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

## Order snapshots

Checkout copies display and financial facts into the order. Subsequent reads
return those saved values, without joining the current menu, restaurant or
customer profile. Renaming a restaurant, changing a price, deleting an item,
changing an address or deactivating a customer must not rewrite order history.

| Snapshot (copied at checkout, never changes) | Reference (ID only) |
| --- | --- |
| item `name`, `unit_price`, `quantity`, `line_total`; order `subtotal`, `total`, `delivery_address`, `restaurant_name`, `created_at` | `customer_id`, `restaurant_id`, item `product_id` |

Reference IDs also remain immutable; they identify the original records but do
not make historical display values follow changes to those records. Lifecycle
fields (`status`, `status_history`, and future deliveries) change by design.

New orders store the restaurant name read during checkout. If the restaurant is
missing, or its stored name is blank, checkout raises the existing
unavailable-item error (409) and leaves the cart and orders unchanged, as it
does for a blank menu-item name. `restaurant_name` is already in `SNAPSHOT_FIELDS`, so
the atomic update primitive rejects changes to it.

Older orders without a restaurant-name snapshot remain readable and return
`restaurant_name: null`. The current name is not a reliable historical value, so
we neither backfill the file nor substitute a current name in API responses.
After account deactivation an administrator can still retrieve the order, even
though the deactivated customer cannot authenticate to read it.

[History integrity tests](../../tests/test_order_history_integrity.py) compare the
entire API response before and after each of the five live-record changes and
also verify that the order file is unchanged.

## Deliveries are part of the order

Delivery records live inside each order's `deliveries` array in `orders.json`.
A single `update_json` transaction can update both the order and its delivery,
so a write failure cannot leave one status advanced and the other unchanged.
The storage validator checks global delivery-ID uniqueness, active-delivery
limits, and the order/delivery state combinations before any replacement.

The trade-offs are a growing orders file and a scan across orders for delivery
lookup and ID allocation. Both are acceptable at course scale. The existing
single-process storage lock serializes ID allocation and competing updates;
multiple application processes remain unsupported.

Raw records are for repository/service use. The public `Order.delivery` is a
summary derived from the highest delivery ID, never persisted. Legacy records
without a deliveries list still load. Shared conversion lives in
`app/services/order_snapshot.py`; checkout, lifecycle updates and order reads
import it from there, so they return the same response shape without importing
each other. Future delivery services must change both statuses through
`update_delivery`; advancing an order alone into an inconsistent state is
rejected.

Delivery history is append-only. IDs are allocated as the highest stored ID plus
one, so `update_delivery` and `update_order` reject a result that drops or
renumbers any stored delivery; otherwise a later `create_delivery` could hand out
an ID that already appeared in a response or log.

Shared UTC types and formatting live in `app/schemas/timestamps.py` and remain
importable from `app/schemas/order.py`. Delivery schemas therefore do not import
order schemas, avoiding a circular dependency.
