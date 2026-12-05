# Integrated API contract (M1, M2 and implemented M3 operations)

This documents the implemented restaurant/menu, customer/auth, cart, checkout and
order behavior. M1 and M2 operations remain supported by the integrated M3 system. `/openapi.json` is the machine-readable
contract and `/docs` is its interactive view. Examples in those operations are
executed by `tests/test_api_contract.py` using temporary JSON files. They are
illustrative data, not extra restaurants or products loaded into the application.
M3 management order, cancellation, delivery and report operations are documented
below.

## Transport and operations

Default origin: `http://127.0.0.1:8000`. Requests with bodies use
`Content-Type: application/json`. Successful bodies and 404/422 errors are JSON;
500 storage errors are plain text. Menu-item DELETE returns 204 without a body;
cart-item removal and cart clearing return 200 with the updated `CartRead` JSON.
See the [M3 evidence index and release procedure](milestones/M3.md) (and [M2](milestones/M2.md)) for the assessed-version procedure.

| Method and path | Inputs | Success body | Status codes |
|---|---|---|---|
| GET `/health` | None | `HealthResponse` | 200 |
| GET `/restaurants` | Optional `name`, `cuisine` query strings | `RestaurantRead[]` | 200, 422 (framework validation), 500 |
| POST `/restaurants` | Bearer token, `RestaurantCreate` | `RestaurantRead` | 201, 401, 403, 422, 500 |
| GET `/restaurants/{restaurant_id}` | Integer restaurant ID | `RestaurantRead` | 200, 404, 422, 500 |
| PATCH `/restaurants/{restaurant_id}` | Bearer token, integer restaurant ID, `RestaurantUpdate` | Complete `RestaurantRead` | 200, 401, 403, 404, 422, 500 |
| GET `/restaurants/{restaurant_id}/menu` | Integer restaurant ID | `MenuItemRead[]` | 200, 404, 422, 500 |
| POST `/restaurants/{restaurant_id}/menu` | Bearer token, integer restaurant ID, `MenuItemCreate` | `MenuItemRead` | 201, 401, 403, 404, 422, 500 |
| GET `/restaurants/{restaurant_id}/menu/{product_id}` | Integer restaurant and product IDs | `MenuItemRead` | 200, 404, 422, 500 |
| PATCH `/restaurants/{restaurant_id}/menu/{product_id}` | Bearer token, integer IDs, `MenuItemUpdate` | Complete `MenuItemRead` | 200, 401, 403, 404, 422, 500 |
| DELETE `/restaurants/{restaurant_id}/menu/{product_id}` | Bearer token, integer restaurant and product IDs | No body | 204, 401, 403, 404, 422, 500 |
| GET `/orders` | Management bearer token; optional `status`, positive integer `restaurant_id` | `Order[]`, ascending `order_id` | 200, 401, 403, 422, 500 |
| GET `/orders/{order_id}` | Management bearer token; positive integer order ID | `Order` | 200, 401, 403, 404, 422, 500 |
| POST `/orders/{order_id}/status` | Management bearer token; positive integer order ID; `OrderStatusUpdate` | Updated `Order` | 200, 401, 403, 404, 409, 422, 500 |

`/` redirects to `/app/` (307). Static frontend pages under `/app/` and framework
documentation routes are not business API operations and are excluded from the
generated business-operation schema. There is no restaurant DELETE endpoint.

`/health` returns `{"status":"ok"}` with a literal `ok` response model. It is a
liveness check, not a storage-readiness check; it still returns 200 if JSON files
are unavailable. Restaurant and menu writes require a `restaurant_owner` or
`admin` bearer token (see [management authorization](#restaurant-and-menu-write-authorization-78));
browsing stays public.

## Search and reads

- `name`: case-insensitive literal substring of the restaurant name, with
  surrounding query whitespace ignored. Punctuation is not a regex or wildcard.
- `cuisine`: case-insensitive exact match, also trimming query whitespace.
- Omitted/blank filters impose no restriction. Both supplied filters must match.
- Restaurant and menu lists retain storage order; no pagination is implemented.
- No matching restaurants, an empty restaurant store, or an existing restaurant
  with an empty menu returns 200 with `[]`. A missing restaurant returns 404.
- Menu reads include unavailable items. Item reads require ownership by the
  restaurant in the path; unknown and wrong-owner items both return 404.
- Path IDs must parse as integers (otherwise 422). Unknown integer IDs, including
  zero/negative values absent from storage, return 404 rather than validation errors.

Example: `GET /restaurants?name=caf%C3%A9&cuisine=Fusion`.

## Models and field rules

### Restaurants

`RestaurantCreate` requires `name`, `cuisine` and `location`. `location` requires
`address`, `city`, `province`, `postal_code`. These required strings are trimmed
and must remain nonblank. Optional `description` and `logo_url` accept strings or
null. `hours` is null or an object whose optional weekday fields (`monday` through
`sunday`) are strings or null. Hours and URL strings are not validated as business
time ranges or URL formats. Unknown fields and client-supplied `id` are rejected,
including unknown fields inside location/hours.

`RestaurantRead` returns `id`, `name`, `cuisine`, `location`, `description`,
`logo_url`, `hours`. Missing optional data appears as null. A non-null hours object
includes all seven weekday fields, with null for unspecified weekdays.

```json
{
  "name": "Example Café",
  "cuisine": "Fusion",
  "description": "Lunch and dinner",
  "location": {
    "address": "3 Main St", "city": "Kelowna",
    "province": "BC", "postal_code": "V1V 1V3"
  }
}
```

POST this body to `/restaurants`. On empty restaurant storage, 201 returns the
same values plus `"id":1`, `"logo_url":null`, `"hours":null`.

`RestaurantUpdate` accepts only supplied fields. Location/hours merge by subfield;
omitted fields remain unchanged. Required strings and location cannot be null.
`description`, `logo_url`, the entire `hours` object, and individual weekday values
can be cleared with null. Empty top-level or nested update objects return 422.

```json
{"name":"Downtown Café","location":{"city":"Vancouver"},"description":null}
```

PATCH `/restaurants/1` returns the complete updated restaurant, preserving ID,
street, province, postal code, cuisine and any omitted fields. Nulls in the
published OpenAPI examples are preserved explicitly because they mean clearing
data; they must not disappear during schema generation.

### Menu items

`MenuItemCreate` requires `name`, `category` (strings of length at least one), and
`price` (positive, finite number). It defaults `description` and `image` to empty
strings, and `is_available` to true. Unlike restaurant required text, item name
and category currently are not trimmed: whitespace-only nonempty strings are
accepted. Prices use the existing floating-point representation; no currency or
decimal rounding policy is enforced. Input uses Pydantic's existing coercion
rules, not strict scalar types (for example a numeric price string can parse).

Unknown fields, including supplied IDs, are ignored. The server assigns
`product_id` and derives `restaurant_id` from the path. `MenuItemRead` returns
both IDs plus all six editable fields; none of its fields accept null.

```json
{"name":"Soup","description":"Vegetable soup","price":5.0,"category":"Main","image":"","is_available":true}
```

POST `/restaurants/1/menu` returns 201 with these values and the assigned IDs.
With empty product storage, no counter and no stored product references, the
generated product ID is 1.

`MenuItemUpdate` uses the same editable fields and preserves omitted values.
Explicit nulls, empty name/category strings, nonpositive/nonfinite prices and
invalid scalar values return 422. `{}` or an unknown-only body is a no-op for an
existing item and returns its current full representation (200). It may still
rewrite the file; it is not guaranteed to preserve file bytes or timestamps.

```json
{"price":6.5,"is_available":false}
```

PATCH `/restaurants/1/menu/1` changes only price/availability, retaining IDs,
ownership and other fields. DELETE on that same path returns 204 with no body;
repeating the DELETE returns 404. No restaurant cascade operation is implemented.

## IDs, errors and storage limits

Restaurant IDs use 1 for an empty collection, otherwise the maximum stored ID + 1.
Product IDs are allocated across all restaurants from a persistent high-water
mark in `product_ids.json` (`{"last_product_id": n}`). Creation advances it and
deletion preserves it before changing products, under the same reentrant storage
lock. Deleted IDs are not reissued after restart; a failed product write can skip
an ID. Updates retain IDs and ownership; names and prices may change.

On first creation or deletion without a counter, migration seeds it from live
products and product references in any existing `carts.json` and `orders.json`.
Malformed references or a malformed counter return 500 without product changes.
IDs erased before migration and absent from all those files cannot be recovered.
Preserve the counter with backups; deleting or resetting it loses that history.

| Situation | Result |
|---|---|
| Missing restaurant | 404 `{"detail":"Restaurant not found"}` |
| Missing item or item belonging to a different restaurant | 404 `{"detail":"Menu item not found"}` |
| Invalid body/path | 422 with a `detail` array of validation errors |
| File access, JSON parsing or write failure, or a detected stored-data error | 500, plain text `Internal Server Error` |

422 entries include `loc`, `msg`, `type`, and may include `input`/`ctx`. An invalid
restaurant path ID has location `["path","restaurant_id"]`; a bad price has
`["body","price"]`. Nonfinite numeric inputs are serialized safely in errors.
Request validation runs before resource lookup, so an invalid body can produce
422 even when its restaurant ID does not exist. For valid menu requests the
restaurant is checked before item lookup. File access and JSON parsing errors are
not converted to empty lists. Restaurant and product collection reads require a
top-level JSON array: objects (including `{}`), strings, numbers, booleans and
null return 500 before filtering or lookup. A valid empty array `[]` retains
normal empty-list/404 behavior. Rejected validation/ownership requests must not
alter stored records.

Menu writes validate the stored product collection, response fields and
creation field rules without coercing persisted types. Nonpositive, non-integer
or duplicate product IDs are rejected with 500 before writing. Existing records,
including extra metadata, are preserved. The top-level array check on reads is
not full per-record validation: records excluded by a filter may not be validated
by the response model. These checks do not establish integrity of every
stored relationship.

Writes retain Route → Service → Repository → JSON. `FOOD_DELIVERY_DATA_DIR` chooses
the directory; required files must exist, and are not silently initialized.
Restaurant and menu writes serialize read/modify/write and atomically
replace files using the shared transaction. Concurrent creation requests within
one process allocate unique product IDs and preserve records; concurrent updates
preserve changes to fields they omit. Deletions preserve concurrent creations and
updates through the same lock. Reads take the same lock, so no read has the
file open during a replacement, which Windows does not allow (#117). Atomic
replacement alone is not a transaction.
Use one application worker on a local filesystem, with no external writers.
See [the JSON write decision](decisions/json-writes.md) for durability limits.

## Verification

Run `python -m pytest tests/test_api_contract.py -v`, then the full pytest suite.
The contract tests call every documented success example, compare real 404/422/500
responses with the published examples, verify bodyless 204, null-clearing, item
ownership, no-op updates, no ID reuse and health behavior with missing storage.
Existing restaurant/menu tests cover the remaining search and write edge cases.
All writes target temporary files; representative `data/` files stay unchanged.

The same file also checks this document against `/openapi.json`. Every business
operation appears exactly once as a row of a table whose header starts with
`Method and path` and ends with `Status codes`. The row's first cell starts with
the method and the backticked path (``GET `/orders/{order_id}` ``), and the
three-digit numbers in its last cell must equal the operation's declared
`responses`. Every operation also needs a summary and description, and every
parameter needs a description and an example.

# M2 customer and auth contract (#72)

Schemas (`app/schemas/customer.py`, `app/schemas/auth.py`) and storage
(`app/repositories/customer_repo.py`, `data/customers.json`) are implemented.
Registration and sign-in endpoints are implemented by #73; profile and
deactivation endpoints by #75 (see [profile and deactivation](#profile-and-deactivation-75)).
Bearer authentication guards (#77) and restaurant/menu role enforcement (#78)
are implemented.

| Method and path | Inputs | Success body | Status codes |
|---|---|---|---|
| POST `/customers` | `CustomerCreate` | `CustomerRead` | 201, 409, 422, 500 |
| POST `/auth/login` | `LoginRequest` | `TokenResponse` | 200, 401, 403, 422, 500 |
| GET `/customers/{customer_id}` | Bearer token | `CustomerRead` | 200, 401, 403, 404, 422, 500 |
| PATCH `/customers/{customer_id}` | Bearer token, `CustomerUpdate` | `CustomerRead` | 200, 401, 403, 404, 422, 500 |
| POST `/customers/{customer_id}/deactivate` | Bearer token | `CustomerRead` | 200, 401, 403, 404, 422, 500 |

| Situation | Result |
|---|---|
| Email already registered (trimmed, case-insensitive) | 409 `{"detail":"Email is already registered"}` |
| Wrong email or password; missing or invalid token | 401 `{"detail":"Invalid credentials"}` |
| Deactivated account, or another customer's profile without `admin` role | 403 `{"detail":"Forbidden"}` |
| Unknown customer ID | 404 `{"detail":"Customer not found"}` |

## Models

- `CustomerCreate`: `name`, `phone` (trimmed, nonblank), `email` (trimmed,
  lowercased, `local@domain.tld`, at most 254 characters), `password` (8–128
  characters) and `delivery_address` (`address`, `city`, `province`,
  `postal_code`, trimmed and nonblank). Unknown fields, `id`, `role` and
  `is_active` are rejected; the server assigns `role: "customer"` and
  `is_active: true`.
- `CustomerUpdate`: optional `name`, `phone`, `delivery_address`; the address
  merges by subfield. Empty objects, nulls and other fields return 422.
- `CustomerRead`: `id`, `name`, `email`, `phone`, `delivery_address`, `role`
  (`customer`, `restaurant_owner`, `admin`, or `driver`), `is_active`. Never includes
  the password hash.
- `LoginRequest`: `email`, `password`. `TokenResponse`: `access_token`,
  `token_type: "bearer"`, `customer` (`CustomerRead`).

## Storage

Each stored record is a `CustomerRead` plus `password_hash`; plaintext
passwords are never stored. IDs start at 1, then the maximum stored ID + 1;
accounts are deactivated, not deleted, so IDs are not reused. Writes use the
shared transaction and preserve other records and extra metadata. Malformed
storage (invalid JSON, non-array, invalid records or roles, nonpositive or
duplicate IDs, duplicate emails) is rejected with 500 without overwriting the
file. Duplicate-email and unknown-ID writes leave the file unchanged.

# M2 cart contract (#81)

Schemas (`app/schemas/cart.py`) and storage (`app/repositories/cart_repo.py`,
`data/carts.json`) are implemented. Create and read endpoints are implemented by
#82 (see [active cart endpoints](#active-cart-endpoints-82)) and adding items by
#84 (see [add to cart](#add-to-cart-84)); updating, removing and clearing by #86 (see
[update, remove and clear](#update-remove-and-clear-86)). All require the cart
owner's bearer token and an active account.

| Method and path | Inputs | Success body | Status codes |
|---|---|---|---|
| POST `/customers/{customer_id}/cart` | Bearer token | `CartRead` | 200 (existing), 201, 401, 403, 404, 422, 500 |
| GET `/customers/{customer_id}/cart` | Bearer token | `CartRead` | 200, 401, 403, 404, 422, 500 |
| POST `/customers/{customer_id}/cart/items` | Bearer token, `CartItemAdd` | `CartRead` | 200, 401, 403, 404, 409, 422, 500 |
| PATCH `/customers/{customer_id}/cart/items/{product_id}` | Bearer token, `CartItemUpdate` | `CartRead` | 200, 401, 403, 404, 422, 500 |
| DELETE `/customers/{customer_id}/cart/items/{product_id}` | Bearer token | `CartRead` | 200, 401, 403, 404, 422, 500 |
| DELETE `/customers/{customer_id}/cart/items` | Bearer token | `CartRead` | 200, 401, 403, 404, 422, 500 |

| Situation | Result |
|---|---|
| Customer has no cart, or the cart has no such item | 404 `{"detail":"Cart not found"}` / `{"detail":"Cart item not found"}` |
| Unknown menu item | 404 `{"detail":"Menu item not found"}` |
| Unavailable item, or item from another restaurant while the cart is not empty | 409 `{"detail":"Menu item is unavailable"}` / `{"detail":"Cart contains items from another restaurant"}` |

## Models and calculation

- `CartItemAdd`: `product_id` (positive integer), `quantity` (default 1).
  `CartItemUpdate`: `quantity`. Quantities are JSON integers `>= 1`; strings,
  booleans and decimals return 422. Prices, names and restaurant come from the
  menu item, never the client. Unknown fields return 422.
- `CartRead`: `cart_id`, `customer_id`, `restaurant_id`, `items`, `subtotal`,
  `total`. Each item has `product_id`, `name`, `unit_price`, `quantity`,
  `line_total`. `restaurant_id` is null exactly when `items` is empty; a product
  appears at most once (adding it again increases its quantity).
- `line_total` = `unit_price` × `quantity`, `subtotal` = sum of line totals,
  each rounded to 2 decimals. `total` = `subtotal` (no tax, fees or delivery
  charge). Totals are calculated on every read and never stored. Checkout (#90)
  recalculates from current menu prices.

## Storage

Each record is a `CartRead` without the calculated totals, plus optional internal
`checkout_generation` (a non-negative integer, default 0 for legacy records).
Order consumption receipts determine whether that generation is empty; public
cart responses do not expose this metadata. A customer has at
most one cart, which is their active cart; clearing it keeps its `cart_id`.
IDs start at 1, then the maximum stored ID + 1; carts are not deleted, so IDs
are not reused. Writes use the shared transaction and preserve other records
and extra metadata. Malformed storage (invalid JSON, non-array, invalid
records or quantities, inconsistent `restaurant_id`, duplicate products,
nonpositive or duplicate cart IDs, more than one cart per customer) is
rejected with 500 without overwriting the file.
# M2 order contract (#89)

Schemas (`app/schemas/order.py`) and storage (`app/repositories/order_repo.py`,
`data/orders.json`) are implemented. Checkout is implemented by #90 (see
[checkout](#checkout-90)); order retrieval by #92 (see
[order retrieval](#order-retrieval-92)). Checkout requires the customer's own bearer
token and an active account, like the cart endpoints; order reads also allow administrators.

| Method and path | Inputs | Success body | Status codes |
|---|---|---|---|
| POST `/customers/{customer_id}/checkout` (#90) | Bearer token | `Order` | 201, 401, 403, 404, 409, 422, 500 |
| GET `/customers/{customer_id}/orders` (#92) | Bearer token | `Order[]` | 200, 401, 403, 404, 422, 500 |
| GET `/customers/{customer_id}/orders/{order_id}` (#92) | Bearer token | `Order` | 200, 401, 403, 404, 422, 500 |

| Situation | Result |
|---|---|
| Customer has no cart | 404 `{"detail":"Cart not found"}` |
| Cart has no items | 409 `{"detail":"Cart is empty"}` |
| A cart item is no longer on the menu, is unavailable, or its restaurant no longer exists | 409 `{"detail":"Menu item is unavailable"}` |
| Unknown order ID, or an order belonging to another customer | 404 `{"detail":"Order not found"}` |

Checkout (#90) reads the current menu, so changed prices are not an error: the
order uses the current price and name. A successful order consumes the cart;
a failed one leaves it unchanged. Orders are listed in creation
order (ascending `order_id`).

## Models and snapshot rules

- `Order`: `order_id`, `customer_id`, `restaurant_id`, `restaurant_name`, `delivery_address`
  (the customer `DeliveryAddress` at checkout), `items`, `subtotal`, `total`,
  `status`, `created_at`, `status_history`, `delivery`. New snapshots with unknown fields
  are rejected.
- `restaurant_name`: the nonblank restaurant name copied at checkout (#147).
  Orders saved before this field was introduced return `null`; reads never
  backfill it from the current restaurant. New checkout orders always include
  the current name. It cannot be changed by later lifecycle updates.
- `OrderItem`: `product_id`, `name`, `unit_price` (> 0), `quantity` (JSON
  integer >= 1), `line_total`. At least one item; a product appears once.
- `status`: one of `placed`, `preparing`, `ready_for_pickup`,
  `out_for_delivery`, `delivered`, `cancelled` (#140). Checkout creates `placed`
  orders; see [M3 order lifecycle contract](#m3-order-lifecycle-contract) for the
  allowed changes.
- `status_history`: `OrderStatusChange[]` (`status`, `at`), oldest first. It is
  always present in responses and starts with `placed` at `created_at`.
- `delivery`: `DeliverySummary` for the embedded delivery with the highest
  `delivery_id`, or `null` if none exists (#150). It is derived on every public
  response and never stored in `orders.json`; raw `deliveries` and
  `cart_consumption` are not exposed in the customer's order response.
- `created_at`: UTC ISO 8601 with a `Z` suffix, for example
  `2026-11-04T18:30:00Z` (fractional seconds allowed). `utc_timestamp()` formats it.
- Unlike carts, an order is a historical record: `line_total`, `subtotal` and
  `total` are stored, not recalculated from the menu. They must stay consistent:
  `line_total` = `unit_price` x `quantity` rounded to 2 decimals, `subtotal` = sum
  of line totals rounded to 2 decimals, and `total` = `subtotal` (no tax, fees or
  delivery charge in M2). Inconsistent snapshots are rejected.

## Order storage

Each record contains an `Order`; checkout also stores an internal
`cart_consumption` receipt with `cart_id` and `generation`, excluded from public
order responses. Order IDs start at 1, then the maximum stored ID + 1,
allocated and appended in one shared transaction; concurrent checkouts get unique
IDs. Orders are append-only, so IDs are never reused. Writes preserve other
records and extra top-level metadata. Malformed storage (invalid JSON, non-array,
invalid records, statuses or timestamps, inconsistent totals, nonpositive or
duplicate order IDs) is rejected with 500 without overwriting the file; a missing
file is not recreated.

Verification: `python -m pytest tests/test_order_repo.py -q`. Explicit snapshot
fixtures cover schema validation, total consistency, timestamps, ID allocation
across a fresh process, concurrent creation, lookups and malformed storage.

### Checkout (#90)

POST `/customers/{customer_id}/checkout` (no body) returns 201 with the saved
`Order`. Access matches the cart routes: 401 for missing or invalid credentials,
403 for a deactivated account, another customer or a non-customer role.

1. The cart must exist (404 `Cart not found`) and have items (409 `Cart is empty`).
2. Each item is re-read from the current menu. It must still exist, belong to the
   cart's restaurant, be available with a nonblank name, and its restaurant must
   exist; otherwise 409 `Menu item is unavailable`. Current names and prices are
   used, so a price change is not an error. A total outside the finite numeric
   range returns 422 `Cart total is too large`.
3. The order snapshot (status `placed`, current UTC `created_at`, a
   `status_history` of `placed` at that `created_at`, the customer's
   current `delivery_address`, the restaurant name at checkout, stored totals) and its cart-consumption receipt are
   saved together in one atomic replacement of `orders.json`. That receipt makes
   the cart empty (`restaurant_id: null`, same `cart_id`). Checkout does not write
   `carts.json` or require a rollback.

Failure safety and concurrency:

- Checkout holds the same per-cart lock as adding, setting a quantity, removing,
  clearing and repository `update_by_id`. After a successful order, waiting edits
  see the consumed cart:
  an add starts empty, setting or removing a purchased item returns 404
  `Cart item not found`, and clear succeeds.
- Concurrent checkouts of the same cart create one order; the others see an
  empty cart (409).
- A failed order write leaves cart file bytes and `orders.json` unchanged. There
  is no separate cart-clear write that can fail after the order is saved. Waiting
  edits apply to the original cart after a failed order write.
- Cart reads hold the storage lock while reading carts and consumption receipts.
  They see a coherent state and never a transient empty cart from a failed order.
- Raw `carts.json` retains the purchased items until the next successful mutation,
  which starts from the effective empty cart and persists generation + 1. Always
  access carts through the repository; back up and restore carts and orders
  together. Public cart and order response shapes are unchanged.
- Locks are per process: run one application worker on a local filesystem with
  no external writers. The directory entry is not synced; power-loss durability
  remains limited (see [the write decision](decisions/json-writes.md)).

Verification: `python -m pytest tests/test_checkout.py tests/test_checkout_integrity.py
tests/test_checkout_atomicity.py tests/test_product_identity_migration.py -q`.

### Order retrieval (#92)

GET `/customers/{customer_id}/orders` returns that customer's stored orders in
ascending `order_id` (200 `[]` when there are none). GET
`/customers/{customer_id}/orders/{order_id}` returns one order. The issue's
`/orders/{order_id}` wording maps to this customer-scoped path.

- Access uses `require_account_access` (#75): an active account reads its own
  orders; an `admin` may read any customer's orders, including a deactivated
  customer's (orders are historical records). Reads never modify storage.
- Order of checks: 401 credentials, 403 deactivated caller or another account
  without the admin role, 422 non-positive or non-integer IDs, then 404.
- 404 `{"detail":"Order not found"}` for an unknown order or an order belonging to
  another customer under this path, so other customers' order IDs are not revealed.
  404 `{"detail":"Customer not found"}` is reachable only by administrators.
- Responses are the stored snapshots, never recalculated: later menu price, name
  or availability changes, and deleted menu items, leave them unchanged. Extra
  stored metadata is not returned. Malformed `orders.json` returns 500 unchanged.

Verification: `python -m pytest tests/test_order_retrieval.py -q` covers history
and single reads, ownership and admin access, 401/403/404/422, snapshot integrity
after menu edits and deletion, restart persistence, storage errors and OpenAPI.

## M3 order lifecycle contract

Statuses: `placed` → `preparing` → `ready_for_pickup` → `out_for_delivery` →
`delivered`, or `cancelled`. `delivered` and `cancelled` are terminal.
`app/services/order_lifecycle.py` holds the single transition table:

| From | To | Allowed actors |
| --- | --- | --- |
| `placed` | `preparing` | `management` |
| `preparing` | `ready_for_pickup` | `management` |
| `ready_for_pickup` | `out_for_delivery` | `delivery` |
| `out_for_delivery` | `delivered` | `delivery` |
| `placed` | `cancelled` | `customer`, `management` |
| `preparing` | `cancelled` | `management` |

Any other `(current, target, actor)` combination, including any change out of
a terminal status, raises `InvalidOrderTransitionError`: 409
`{"detail":"Cannot change order status from <current> to <target>"}` once a
route exposes it. An unknown order ID raises `OrderRecordNotFoundError`: 404
`{"detail":"Order not found"}`. This task adds no HTTP routes.

`status_history` format:

```json
"status_history": [
  {"status": "placed", "at": "2026-11-04T18:30:00Z"},
  {"status": "preparing", "at": "2026-11-04T18:41:07.512340Z"}
]
```

- Each `at` uses the `created_at` timestamp format. The first entry is `placed`
  at exactly `created_at`. The last entry's `status` equals `status`, and
  timestamps never decrease (compared as times, not strings).
- Every accepted change appends one entry. Entries are never edited or removed.
- Orders stored before M3 have no `status_history`. They are valid only while
  `placed` and are returned with `[{"status": "placed", "at": created_at}]`.
  Storage keeps them as written until their first status change.
- `order_repo.update_order` performs the status check and the write in one
  storage transaction. Of two concurrent conflicting changes, exactly one
  succeeds and the other gets 409. Snapshot fields (`order_id`, `customer_id`,
  `restaurant_id`, `restaurant_name`, `delivery_address`, `items`, `subtotal`,
  `total`, `created_at`, `cart_consumption`) can never change. A failed update
  leaves `orders.json` unchanged.

Verification: `python -m pytest tests/test_order_lifecycle.py tests/test_checkout.py -q`.
Decision: [M3 orders and deliveries](decisions/m3-orders-and-deliveries.md).

## Registration and sign-in (#73)

POST `/customers` with this JSON body returns 201 and `CustomerRead`:

```json
{
  "name": "Ada", "email": "ada@example.com", "password": "example-password",
  "phone": "250-555-0100",
  "delivery_address": {
    "address": "1 Main St", "city": "Kelowna",
    "province": "BC", "postal_code": "V1V 1V1"
  }
}
```

POST `/auth/login` with `{"email":"ada@example.com","password":"example-password"}`
returns 200 with `{"access_token":"<opaque token>","token_type":"bearer","customer":{...}}`.
Registration does not issue a token. Email matching ignores surrounding whitespace
and case; passwords are exact, including whitespace and Unicode. Wrong passwords
and unknown accounts return the same 401 error with `WWW-Authenticate: Bearer`.
A correct password for a deactivated account returns 403. Login does not write
customer storage. Credential request validation returns 422 without `input` or
`ctx` fields, preventing passwords from being echoed in errors.

Passwords use salted scrypt, stored as
`scrypt$16384$8$1$<16-byte salt hex>$<64-byte digest hex>` (N=16384, r=8, p=1).
Each registration generates a fresh salt. Verification uses constant-time digest
comparison. Malformed or unsupported stored password hashes return 500.

### Bearer credential contract for #77

- Send `Authorization: Bearer <access_token>` to future protected operations.
- Tokens are opaque, generated from 32 random bytes using URL-safe encoding.
  They are not JWTs and contain no client-readable identity or role claims.
- Sessions expire one hour after issuance, with no sliding renewal. Sign in
  again to obtain a new token. Each login creates an independent session.
- The single application process holds only SHA-256 token digests, customer IDs
  and expiry times in memory. Restarting the server invalidates all tokens;
  persisted accounts can still sign in after restart. Multiple workers are
  unsupported, consistent with the JSON storage model.
- `app.core.customer_auth.resolve_token(token)` returns the customer ID or
  `None` for unknown/expired tokens. Downstream guards must re-read the customer
  on every request and enforce active status, roles and ownership. Resolving a
  token alone does not authorize access. This task does not protect existing
  restaurant/menu endpoints or implement logout/refresh endpoints.

Verification: `python -m pytest tests/test_customer_auth.py tests/test_customer_repo.py -q`.
Tests use temporary storage and cover real-process restart/login, duplicate and
invalid registration, inactive accounts, storage failures, token expiry and
tampering, password secrecy, and generated OpenAPI request/response contracts.

### Authentication and authorization guards (#77)

`app/core/auth.py` provides reusable FastAPI dependencies:

| Dependency | Behavior |
|---|---|
| `get_current_customer` | Resolve the bearer token and reload the active account from storage; return `CustomerRead` without its password hash. Accepts any supported role. |
| `require_roles(*roles)` | Require one of the explicitly allowed roles from `customer`, `restaurant_owner`, `admin`, and `driver`. Each guard grants only its listed roles. An empty allowlist denies everyone. Unknown role names raise `ValueError` when the guard is defined. |
| `require_management` | Require `restaurant_owner` or `admin`. |
| `require_admin` | Require `admin`. |
| `require_driver` | Require `driver`. |
| `require_driver_or_admin` | Require `driver` or `admin`. |
| `require_customer_owner` | Require the `customer` role and a matching `customer_id` path parameter. No admin bypass; endpoints allowing administrators must define that policy separately. |

Compose the dependencies with `Depends`, for example:

```python
from typing import Annotated
from fastapi import Depends
from app.core.auth import require_roles
from app.schemas.customer import CustomerRead

def manage_menu(
    account: Annotated[CustomerRead, Depends(require_roles("restaurant_owner", "admin"))],
):
    ...
```

Missing, malformed, unknown, expired or tampered credentials, and tokens for
removed accounts, return 401 `{"detail":"Invalid credentials"}` with
`WWW-Authenticate: Bearer`. Tokens must be sent in the `Authorization` header;
query parameters and cookies do not authenticate a request. Inactive accounts,
disallowed roles and failed ownership checks return 403 `{"detail":"Forbidden"}`.
Account state and role changes apply on the next request, including to existing
tokens. Storage failures remain 500; the guards do not write account data.

Composed routes declare HTTP bearer security in OpenAPI. This issue provides the
guards; #78 applies them to restaurant/menu writes and #75 to customer operations.

Verification: `python -m pytest tests/test_auth_guards.py -q`. Isolated tests cover
the full role matrix, ownership, deactivation and role changes after sign-in,
token rejection, storage errors, secret exclusion and OpenAPI composition.
Implementation references (retrieved through Exa):
[FastAPI HTTPBearer](https://fastapi.tiangolo.com/reference/security/#fastapi.security.HTTPBearer),
[current-user dependencies](https://fastapi.tiangolo.com/tutorial/security/get-current-user/),
[dependency composition](https://fastapi.tiangolo.com/reference/dependencies/).

### Restaurant and menu write authorization (#78)

POST/PATCH `/restaurants` and POST/PATCH/DELETE `/restaurants/{restaurant_id}/menu...`
depend on `require_management` (`require_roles("restaurant_owner", "admin")`).
All GET browsing routes stay public. Writes without valid bearer credentials
return 401 `{"detail":"Invalid credentials"}` with `WWW-Authenticate: Bearer`;
customers, drivers, and inactive accounts receive 403 `{"detail":"Forbidden"}`.
Authentication is checked before request validation, so an unauthenticated
invalid body returns 401, not 422. Rejected requests do not modify storage.
OpenAPI declares HTTP bearer security and 401/403 examples on the five writes only.
Restaurants have no stored owner yet, so any active restaurant owner may manage
any restaurant.

No API route assigns roles. `python -m scripts.set_role EMAIL ROLE` (#123) sets
the role of a registered account locally. Run it with the server stopped.
Accepted roles are `customer`, `restaurant_owner`, `admin`, and `driver`.

The frontend sends `sessionStorage["accessToken"]`, stored by the sign-in page
(#95), as a bearer token when present. On 401 it clears the stored session and
shows "Sign in to continue." or, if a token was sent, "Your session has expired.
Sign in again."; on 403 it shows "This account is not allowed to do that."

Verification: `python -m pytest tests/test_management_auth.py -q` covers 401/403
on every write, owner/admin success, public reads and OpenAPI security; existing
write tests use a seeded restaurant owner. Browser tests sign in through
`/auth/login` and cover a rejected write before an authorized one.

### Profile and deactivation (#75)

GET/PATCH `/customers/{customer_id}` and POST `/customers/{customer_id}/deactivate`
depend on `require_account_access`. Every active signed-in account, including a
driver, may manage its own profile. An `admin` may manage any account.

- Order of checks: 401 credentials, 403 inactive account or another account,
  422 request validation, then 404 `{"detail":"Customer not found"}` (reachable
  only by administrators). Rejected requests do not modify storage.
- PATCH accepts `CustomerUpdate` and persists all supplied fields in one
  transaction; `delivery_address` merges by subfield and text is trimmed.
- Deactivation persists `is_active: false`, keeps the record and ID (IDs are not
  reused) and returns the updated `CustomerRead`. Existing tokens then receive
  403, and sign-in returns 403.
- `customer_service.require_active_customer(customer_id)` is the shared check for
  Cart and Checkout. It returns `CustomerRead`, or raises `CustomerNotFoundError`
  or `InactiveCustomerError`.

Verification: `python -m pytest tests/test_customer_profile.py -q`. Isolated tests
cover profile reads, partial and address updates, 401/403/404/422 without storage
changes, deactivation, restart persistence in a fresh process, active-customer
validation and OpenAPI security.

### Active cart endpoints (#82)

`GET` and `POST /customers/{customer_id}/cart` (`app/routes/cart.py`,
`app/services/cart_service.py`) depend on `require_customer_owner`: only the
active `customer` whose ID is in the path may use the cart. Administrators,
restaurant owners, and drivers receive 403, including for their own IDs.

- POST creates an empty cart and returns 201, or returns the existing cart
  unchanged with 200. It never creates a second active cart; a concurrent create
  falls back to the stored cart.
- GET returns 200 with the cart, or 404 `{"detail":"Cart not found"}` when the
  customer has none.
- Both return `CartRead` with backend-calculated `line_total`, `subtotal` and
  `total`. An empty cart is `{"cart_id":1,"customer_id":1,"restaurant_id":null,"items":[],"subtotal":0.0,"total":0.0}`.
- Check order: 401 credentials, 403 inactive account or non-customer role,
  422 invalid ID, 403 another customer's ID, then cart storage. The service also calls
  `customer_service.require_active_customer`. Rejected requests and malformed
  `carts.json` (500) leave storage unchanged.

Verification: `python -m pytest tests/test_cart_api.py -q`. Isolated service and
API tests cover empty and existing carts, totals, idempotent creation including
a concurrent create, 401/403/422/500 without storage changes, deactivation,
restart persistence in a fresh process and OpenAPI security.

### Add to cart (#84)

POST `/customers/{customer_id}/cart/items` with `CartItemAdd` (for example
`{"product_id":1,"quantity":2}`) returns 200 and the updated `CartRead`. It uses
the same owner and active-customer checks as #82.

- The cart must already exist (POST `/customers/{customer_id}/cart`); otherwise
  404 `{"detail":"Cart not found"}`.
- The product is looked up by ID through `catalog.get_orderable_item`, the same
  check checkout uses.
  Unknown products, and products whose restaurant no longer exists, return 404
  `{"detail":"Menu item not found"}`. `is_available` must be `true` and the name
  nonblank, otherwise 409 `{"detail":"Menu item is unavailable"}`.
- Name, `unit_price` and `restaurant_id` come from the stored menu item. The first
  item sets the cart's `restaurant_id`; an item from another restaurant while the
  cart has items returns 409 `{"detail":"Cart contains items from another restaurant"}`.
- Adding a product already in the cart adds to its quantity and refreshes its name
  and unit price from the menu. Quantities have no upper bound beyond the schema.
- Check order after authentication: 422 body, 404 cart, 404 menu item, 409
  unavailable, 409 other restaurant. The restaurant rule and quantity aggregation
  run inside the cart storage transaction against the stored cart, so concurrent
  adds cannot mix restaurants or lose quantity. Rejected requests and malformed
  `carts.json` or `products.json` (500) leave `carts.json` unchanged.
- If the resulting line totals or subtotal exceed the finite numeric range,
  the request returns 422 `{"detail":"Cart total is too large"}` without writing.
  This check includes existing quantities and other lines inside the transaction.

Verification: `python -m pytest tests/test_cart_add.py -q` covers valid adds,
aggregation, totals rounding, unavailable, unknown and orphaned items,
cross-restaurant conflicts, invalid bodies, missing carts, deactivation, 401 and
cross-customer 403, malformed storage, concurrent adds, restart persistence and OpenAPI.

### Update, remove and clear (#86)

All three return 200 and the updated `CartRead`, with the same owner and
active-customer checks as #82.

- PATCH `/customers/{customer_id}/cart/items/{product_id}` with `CartItemUpdate`
  (for example `{"quantity":3}`) sets the quantity; it does not add to it. The
  stored name and unit price are kept and totals are recalculated.
- DELETE `/customers/{customer_id}/cart/items/{product_id}` removes the item.
- DELETE `/customers/{customer_id}/cart/items` removes every item. It keeps the
  `cart_id` and succeeds on an already empty cart.
- When the cart becomes empty, `restaurant_id` becomes null and `subtotal` and
  `total` are 0, so items from any restaurant can be added next.
- Errors after authentication: 422 for an invalid body or a nonpositive or
  non-integer `product_id`, 404 `{"detail":"Cart not found"}` when the customer
  has no cart, and 404 `{"detail":"Cart item not found"}` when the product is not
  in the cart. Changes run inside the cart storage transaction against the
  stored cart. Rejected requests and malformed `carts.json` (500) leave the file
  unchanged.
- A quantity update whose line totals or subtotal exceed the finite numeric
  range returns 422 `{"detail":"Cart total is too large"}` before writing.

Verification: `python -m pytest tests/test_cart_edit.py -q` covers all three
operations, invalid quantities and IDs, missing carts and items, 401, deactivated
and cross-customer 403, malformed storage, concurrent updates, restart
persistence and OpenAPI.

## Management order API (#141)

All three `/orders` operations require an active `restaurant_owner` or `admin`
bearer session. Owners can access orders across all restaurants; restaurant
ownership scoping is outside this milestone's implementation (D6). Customer
order reads remain under `/customers/{customer_id}/orders`.

`GET /orders` returns stored snapshots in ascending `order_id` order. The optional
`status` filter accepts any of the six `OrderStatus` values; `restaurant_id` must
be a positive integer. Filters combine with AND. No matching orders, including
an unknown restaurant ID, returns `200 []`; a missing or corrupt orders file is
instead a storage error. Reads never recalculate historical prices or addresses.
For example: `GET /orders?status=preparing&restaurant_id=101`.

`GET /orders/{order_id}` returns one stored snapshot with status history, or
`404 {"detail":"Order not found"}`. Internal fields such as `cart_consumption`
and unrecognized storage metadata are excluded from these management reads.
Legacy `placed` orders without history include their implied initial history in
responses, without rewriting storage.

`POST /orders/{order_id}/status` accepts an `OrderStatusUpdate` object containing
exactly one required field, `status`: `preparing` or `ready_for_pickup`.

```json
{"status":"preparing"}
```

Starting from a `placed` order, this returns the updated `Order` with status
`preparing` and an appended timestamped history entry. A subsequent request with
`{"status":"ready_for_pickup"}` advances it again. The customer's order endpoint
immediately returns the same persisted status and history. All checkout snapshot
fields remain unchanged. The state check and write use the #140 lifecycle service
inside one storage transaction; failed transitions do not write.

| Code | Condition and response |
| --- | --- |
| 401 | Missing/invalid/expired credentials: `{"detail":"Invalid credentials"}`. |
| 403 | Inactive account, customer or driver: `{"detail":"Forbidden"}`. |
| 404 | Unknown positive order ID on detail or progression: `{"detail":"Order not found"}`. |
| 409 | Invalid progression: `{"detail":"Cannot change order status from X to Y"}`; file unchanged. |
| 422 | Invalid query/path/body: validation errors in a `detail` array; file unchanged. |
| 500 | Storage read/validation/write failure: plain-text `Internal Server Error`. |

Jumping from `placed` to `ready_for_pickup`, repeating `preparing`, or advancing
a cancelled/delivered order returns 409. Requesting `placed`, `cancelled`,
`out_for_delivery`, `delivered`, an unknown/null status, or extra body fields
returns 422. Cancellation belongs to #144 and is not exposed here.

Guards run before field/schema validation (`401 → 403 → 422 → 404/409 → 500`).
Malformed JSON syntax is parsed first and can return 422 before authentication;
permission tests therefore use syntactically valid JSON.

Verification: `python -m pytest tests/test_order_management.py -q` covers filtering,
ordering, legacy reads, management/customer consistency, invalid transitions,
roles and validation precedence, storage failures, and executable Swagger request
examples. `/docs` exposes both progression request examples and the complete
response/error schemas.

## Historical order snapshots (#147)

| Snapshot (copied at checkout, never changes) | Reference (ID only) |
| --- | --- |
| item `name`, `unit_price`, `quantity`, `line_total`; order `subtotal`, `total`, `delivery_address`, `restaurant_name`, `created_at` | `customer_id`, `restaurant_id`, item `product_id` |

IDs retain the original references but reads never recompute snapshot fields
from the current records. Lifecycle fields (`status`, `status_history`, and
future deliveries) are intentionally mutable through their business operations.

Menu price changes, menu item deletion, restaurant renaming, customer address
changes and customer deactivation do not change a saved order's JSON. After
customer deactivation, an active administrator can still read that customer's
order. Legacy orders without `restaurant_name` return `null`, with no data rewrite
or lookup of today's restaurant name. A restaurant missing at checkout, or one
whose stored name is blank (possible only by hand-editing `restaurants.json`),
returns 409 `Menu item is unavailable` without consuming the cart or creating an
order.

Verification: `python -m pytest tests/test_order_history_integrity.py tests/test_checkout.py -q`.
Design: [Order snapshots](decisions/m3-orders-and-deliveries.md#order-snapshots).

## Embedded delivery storage and public models (#150)

Delivery states are `pending`, `assigned`, `picked_up`, `delivered`, `cancelled`.
The active states are `pending`, `assigned`, and `picked_up`. No delivery HTTP
endpoints are introduced by #150; dispatch and progression services follow in
#151 and #153.

- `DeliveryRecord` is stored in an order's `deliveries` list: positive
  `delivery_id`, nullable positive `driver_id`, nullable nonblank `driver_name`
  (copied at assignment), `status`, and nonempty `status_history`.
- `DeliveryStatusChange` has `status` and UTC `at` (same format as `created_at`).
  Unknown fields are rejected in records and history entries. History starts at
  `pending`, ends at the current status, and timestamps never decrease. Assigned,
  picked-up, and delivered records require both the driver ID and name snapshot.
- `Delivery` is the future API read model: `delivery_id`, `order_id`,
  `restaurant_id`, nullable `restaurant_name`, `delivery_address`, nullable
  `driver_id` and `driver_name`, `status`, and `status_history`.
- `DeliverySummary` contains only `delivery_id`, `status`, and nullable
  `driver_name`. Customer order responses derive it from the highest delivery ID,
  including a cancelled latest delivery. They do not expose raw delivery history
  or driver IDs. Orders without `deliveries` remain valid and return
  `"delivery": null` without rewriting the legacy record.

Storage rejects the following inconsistencies, with plain-text 500 from order
reads and no writes from repository mutations:

| Rule | Required invariant |
| --- | --- |
| Delivery identity | `delivery_id` is unique across all orders. |
| Active delivery | Each order has at most one active delivery. |
| Pending/assigned | The containing order is `ready_for_pickup`. |
| Picked up | The containing order is `out_for_delivery`. |
| Order out for delivery | Exactly one embedded delivery is `picked_up`. |
| Order delivered | Its highest-ID delivery is `delivered`. |
| Delivered delivery | The containing order is `delivered` (#153). |
| Derived summary | Stored records must not contain the public `delivery` key. |

`create_delivery(order_id, check)` validates storage, finds the order, runs the
eligibility callback, and allocates `max(delivery_id across all orders) + 1`
inside one transaction. It appends an unassigned `pending` record. An unknown
order raises `OrderRecordNotFoundError` (`Order not found`).

`update_delivery(delivery_id, change)` passes a deep copy of the containing order
and its embedded delivery to the callback. Both statuses can change in the same
write. It re-finds the delivery by ID after the callback, so replacing the list
is supported; removing or changing the target ID is rejected. Deliveries are
append-only: `update_delivery` and `update_order` reject any result that drops or
renumbers a stored delivery, so `create_delivery` never reallocates an ID.
Checkout snapshot fields remain immutable. An unknown ID raises `DeliveryRecordNotFoundError`
(`Delivery not found`). Both functions return `(order, delivery)` with the
internal cart receipt removed from the order, while retaining `deliveries` for
services. Exceptions, inconsistent output, and failed atomic replacement leave
the original file unchanged. The callbacks must perform only in-memory changes;
repository transactions cannot roll back unrelated external side effects.

`find_delivery(delivery_id)` returns that pair or `None` without writing. Public
order conversion is shared by checkout, lifecycle, and order reads through
`to_public_order`; summaries are not passed back into persistence.

Verification: `python -m pytest tests/test_delivery_storage.py tests/test_order_repo.py tests/test_order_retrieval.py -q`.

## Order cancellation (#144)

| Method and path | Guard | Success body | Status codes |
| --- | --- | --- | --- |
| POST `/customers/{customer_id}/orders/{order_id}/cancel` | `require_customer_owner` (no admin bypass) | `Order` | 200, 401, 403, 404, 409, 422, 500 |
| POST `/orders/{order_id}/cancel` | `require_management` (`restaurant_owner`, `admin`) | `Order` | 200, 401, 403, 404, 409, 422, 500 |

Neither route takes a request body. A successful cancellation returns the public
`Order` with status `cancelled` and one appended timestamped `cancelled` history
entry; all checkout snapshot fields are unchanged. The status check and the write
use the #140 lifecycle table inside one `orders.json` transaction, so a failed
check or write leaves the file unchanged. Cancelled orders stay readable through
the customer's order history and the management `/orders` reads.

| Current status | Customer route | Management route |
| --- | --- | --- |
| `placed` | 200 | 200 |
| `preparing` | 409 | 200 |
| `ready_for_pickup` (with or without an active delivery) | 409 | 409 |
| `out_for_delivery`, `delivered`, `cancelled` | 409 | 409 |

An order with an active delivery is always `ready_for_pickup` or
`out_for_delivery` (#150 storage invariant), so it can never be cancelled.

| Code | Condition and response |
| --- | --- |
| 401 | Missing/invalid/expired credentials: `{"detail":"Invalid credentials"}`. |
| 403 | Inactive account; on the customer route any role other than `customer` (including `admin`) or another customer's `customer_id`; on the management route `customer` or `driver`: `{"detail":"Forbidden"}`. |
| 404 | Unknown order ID, or (customer route) an order belonging to another customer: `{"detail":"Order not found"}`, the same answer as reading it. |
| 409 | Status not cancellable by this actor: `{"detail":"Cannot change order status from <current> to cancelled"}`; file unchanged. |
| 422 | Non-positive or non-integer `order_id`: validation errors in a `detail` array. |
| 500 | Storage read/validation/write failure: plain-text `Internal Server Error`; file unchanged. |

Guards run before path validation (`401 → 403 → 422 → 404/409 → 500`).
Services: `order_service.cancel_order_for_customer(customer_id, order_id)` checks
ownership inside the storage transaction before applying the `customer`
transition; `order_service.cancel_order_for_management(order_id)` applies the
`management` transition. Refunds and cancellation reasons are out of scope.

Verification: `python -m pytest tests/test_order_cancellation.py -q`.

## Delivery dispatch API (#151)

Administrators create deliveries and assign drivers; drivers read their own
deliveries. Routes are tagged `Deliveries` and return the `Delivery` read model
from #150. Restaurant name and delivery address come from the order's checkout
snapshot; `driver_name` is copied from the driver's profile at assignment and
is not updated by later profile changes. Creating or assigning a delivery never
changes the order: it stays `ready_for_pickup` until pickup (#153).

| Method and path | Role | Success | Specific errors | Status codes |
| --- | --- | --- | --- | --- |
| POST `/orders/{order_id}/deliveries` | admin | 201 `Delivery` (`pending`, no driver) | 404 `Order not found`; 409 `Order is not ready for pickup` / `Order already has an active delivery` | 201, 401, 403, 404, 409, 422, 500 |
| GET `/deliveries` (optional `?status=`) | admin | 200 `Delivery[]`, ascending `delivery_id` | 422 unknown status | 200, 401, 403, 422, 500 |
| GET `/deliveries/{delivery_id}` | driver or admin | 200 `Delivery` | 403 driver not assigned to it; 404 `Delivery not found` | 200, 401, 403, 404, 422, 500 |
| PUT `/deliveries/{delivery_id}/driver` | admin | 200 `Delivery` (`assigned`) | 404 `Delivery not found` / `Driver not found`; 409 `Account is not an active driver` / `Delivery can no longer be assigned` | 200, 401, 403, 404, 409, 422, 500 |
| GET `/drivers` | admin | 200 `DriverRead[]`, active drivers, ascending `id` | none | 200, 401, 403, 500 |
| GET `/drivers/me/deliveries` | driver | 200 `Delivery[]` assigned to the caller, ascending `delivery_id` | none | 200, 401, 403, 500 |

`DriverAssignment` is `{"driver_id": <positive int>}`; unknown fields are
rejected. `DriverRead` is `{"id", "name", "phone"}` only; email, address, role,
account state and the password hash are never returned.

```json
{"driver_id":4}
```

- **Create.** Only a `ready_for_pickup` order is eligible; every other status
  returns 409 `Order is not ready for pickup`. A ready order with a `pending` or
  `assigned` delivery returns 409 `Order already has an active delivery`. A
  cancelled earlier delivery does not block a new one, which gets the next
  global `delivery_id`. The check, ID allocation and write share one order-file
  transaction (`order_repo.create_delivery`).
- **Assign.** The account is loaded first: unknown ID returns 404 `Driver not
  found`; an inactive account or any role other than `driver` returns 409
  `Account is not an active driver`. Then, inside one transaction, a `pending`
  or `assigned` delivery gets `driver_id`, `driver_name`, `status: "assigned"`
  and an appended `assigned` history entry. Reassignment replaces the driver and
  appends another `assigned` entry. `picked_up`, `delivered` and `cancelled`
  deliveries return 409 `Delivery can no longer be assigned`.
- **Reads.** An unknown delivery ID returns 404 to admins and drivers alike. A
  driver may read only a delivery whose current `driver_id` is theirs (otherwise
  403 `Forbidden`), and `GET /drivers/me/deliveries` lists those in every
  status. After reassignment the previous driver loses access. No matches
  returns `200 []`.
- **Customer view.** `GET /customers/{customer_id}/orders/{order_id}` shows the
  derived `delivery` summary (`delivery_id`, `status`, `driver_name`) as soon as
  a delivery exists and after assignment.

| Code | Condition and response |
| --- | --- |
| 401 | Missing/invalid/expired credentials: `{"detail":"Invalid credentials"}`. |
| 403 | Inactive account or wrong role (customers and restaurant owners on all six routes, drivers on the four admin routes, admins on `/drivers/me/deliveries`), or a driver reading another driver's delivery: `{"detail":"Forbidden"}`. |
| 404 | Unknown order, delivery or driver account, as listed above; storage unchanged. |
| 409 | Ineligible order, active delivery, non-driver account or non-assignable delivery; storage unchanged. |
| 422 | Invalid path ID, status filter or assignment body: validation errors in a `detail` array; storage unchanged. |
| 500 | Storage read/validation/write failure: plain-text `Internal Server Error`; files unchanged. |

Guards run before validation (`401 → 403 → 422 → 404/409 → 500`).
`GET /drivers` and `GET /drivers/me/deliveries` take no parameters or body, so
they document no 422.

Verification: `python -m pytest tests/test_delivery_dispatch.py -q` covers
creation eligibility, listing and filters, assignment and reassignment, driver
scoping, the driver-name snapshot in the customer view, the role matrix with
guard precedence, path/body validation, injected write failures and corrupt
storage, and the executable Swagger assignment example.

## Delivery progress and cancellation (#153)

The assigned driver or an administrator picks up and completes a delivery;
administrators cancel one before pickup. Both routes are tagged `Deliveries`,
return the #150 `Delivery` read model and change the delivery and its order in
one `order_repo.update_delivery` write, so the two can never disagree on disk.

| Method and path | Role | Body | Success | Specific errors | Status codes |
| --- | --- | --- | --- | --- | --- |
| POST `/deliveries/{delivery_id}/status` | driver (assigned) or admin | `DeliveryStatusUpdate` | 200 `Delivery` | 403 other driver; 404 `Delivery not found`; 409 `Cannot change delivery status from X to Y` | 200, 401, 403, 404, 409, 422, 500 |
| POST `/deliveries/{delivery_id}/cancel` | admin | none | 200 `Delivery` (`cancelled`) | 404 `Delivery not found`; 409 `Delivery can no longer be cancelled` | 200, 401, 403, 404, 409, 422, 500 |

`DeliveryStatusUpdate` has exactly one required field, `status`: `picked_up` or
`delivered`; unknown fields and every other value are rejected with 422.

```json
{"status":"picked_up"}
```

| Delivery step | Order step (same write, same timestamp) |
| --- | --- |
| `assigned → picked_up` | `ready_for_pickup → out_for_delivery` |
| `picked_up → delivered` | `out_for_delivery → delivered` |
| `pending`/`assigned → cancelled` | unchanged (`ready_for_pickup`) |

- **Progress.** Both histories gain one entry; the order transition uses the
  #140 lifecycle table with actor `delivery`, and only `status` and
  `status_history` of the order change. `pending → picked_up` (a driver is
  required first), `assigned → delivered`, repeated steps, and any step on a
  `delivered` or `cancelled` delivery return 409 and write nothing.
- **Ownership.** Inside the transaction, a driver whose ID is not the
  delivery's current `driver_id` (another driver's, a reassigned or an
  unassigned delivery) gets 403 `Forbidden`. This check precedes the
  transition check, so a foreign driver never learns the delivery's state
  through a 409. An unknown delivery ID is still 404 for every driver or admin.
  Administrators may act on any delivery.
- **Cancel.** Only `pending` and `assigned` deliveries can be cancelled; the
  driver snapshot is kept for history. The order stays `ready_for_pickup` with
  an unchanged history, so `POST /orders/{order_id}/deliveries` can create a new
  delivery (next global ID) that is then assigned and completed as usual. The
  customer's `delivery` summary shows the cancelled delivery until then.
  Drivers cannot cancel, even their own delivery.
- **Customer view.** `GET /customers/{customer_id}/orders/{order_id}` shows the
  new order status and the `delivery` summary (`picked_up`, then `delivered`)
  immediately.

| Code | Condition and response |
| --- | --- |
| 401 | Missing/invalid/expired credentials: `{"detail":"Invalid credentials"}`. |
| 403 | Inactive account or wrong role (customers and restaurant owners on both routes, drivers on cancel), or a driver acting on a delivery not assigned to them: `{"detail":"Forbidden"}`. |
| 404 | Unknown delivery ID: `{"detail":"Delivery not found"}`; storage unchanged. |
| 409 | Invalid delivery step or non-cancellable delivery, as listed above; storage unchanged. |
| 422 | Invalid path ID or status body: validation errors in a `detail` array; storage unchanged. |
| 500 | Storage read/validation/write failure: plain-text `Internal Server Error`; files unchanged. |

Guards run before validation (`401 → 403 → 422 → 404 → 403 (ownership) → 409 → 500`).
Storage additionally rejects a `delivered` delivery inside an order that is
not `delivered` (see the #150 storage table).

Verification: `python -m pytest tests/test_delivery_progress.py -q` covers the
full pickup and completion path with both histories and the customer view,
every invalid step, driver ownership and admin override, cancellation with
re-dispatch and completion, the role matrix with guard precedence, path/body
validation, injected `os.replace` failures (500, files byte-for-byte
unchanged), and the executable Swagger status examples.

## M3 reports (#157)

All three report operations are read-only `GET` requests that require an active
`admin` bearer session. Every request recomputes the figures from the stored
order snapshots in `orders.json` (one read, no cached aggregates, no writes). The
live menu and restaurant records are never consulted, so later renames, price
changes and menu-item deletions do not change past figures. Empty data returns
`200` with `[]` (or zero counts), never `404`.

| Method and path | Inputs | Success body | Status codes |
| --- | --- | --- | --- |
| GET `/reports/revenue-by-restaurant` | Admin bearer token | `RestaurantRevenue[]` | 200, 401, 403, 500 |
| GET `/reports/top-menu-items` | Admin bearer token; optional `limit` (1-100, default 10) | `MenuItemPopularity[]` | 200, 401, 403, 422, 500 |
| GET `/reports/order-status-counts` | Admin bearer token | `OrderStatusCount[]` | 200, 401, 403, 500 |

`GET /reports/revenue-by-restaurant` returns `RestaurantRevenue[]`:

- Only `delivered` orders count; `cancelled` and in-progress orders never do.
- One row per restaurant with at least one delivered order (`delivered_orders`
  is the number counted). `revenue` is the sum of the stored order `total`
  values, summed in cents and returned as a 2-decimal number.
- Sorted by `revenue` descending; ties by ascending `restaurant_id`.
- `restaurant_name` is the `restaurant_name` snapshot of that restaurant's
  newest (highest `order_id`) order of any status that has one, so a later
  rename shows once a newer order exists; a restaurant with only legacy orders
  (no snapshot) is labelled `"Restaurant #<restaurant_id>"`.

```json
[{"restaurant_id":102,"restaurant_name":"McTest","delivered_orders":1,"revenue":12.1},
 {"restaurant_id":101,"restaurant_name":"Testaurant","delivered_orders":2,"revenue":11.25}]
```

`GET /reports/top-menu-items?limit=10` returns `MenuItemPopularity[]`:

- Every non-cancelled order counts (any status except `cancelled`).
- Grouped by `product_id`: `quantity` is the summed item quantity and
  `order_count` the number of orders containing the item.
- Sorted by `quantity` descending; ties by ascending `product_id`. The first
  `limit` rows are returned. `limit` is an integer from 1 to 100 (default 10);
  `0`, `101`, `abc` or other non-integers return 422.
- `name` is the item-name snapshot from the newest (highest `order_id`) order
  of any status containing the item, so a deleted menu item is still reported
  under the name customers bought it as.

```json
[{"product_id":1,"name":"Taco","quantity":5,"order_count":2},
 {"product_id":3,"name":"Bowl","quantity":2,"order_count":1},
 {"product_id":2,"name":"Soda","quantity":2,"order_count":2}]
```

`GET /reports/order-status-counts` returns `OrderStatusCount[]`: exactly one
row per order status in lifecycle order (`placed`, `preparing`,
`ready_for_pickup`, `out_for_delivery`, `delivered`, `cancelled`), with `count`
`0` when no order has that status.

```json
[{"status":"placed","count":1},{"status":"preparing","count":1},
 {"status":"ready_for_pickup","count":0},{"status":"out_for_delivery","count":0},
 {"status":"delivered","count":3},{"status":"cancelled","count":1}]
```

| Code | Condition and response |
| --- | --- |
| 200 | Report rows as above; `[]` (or all-zero counts) when nothing qualifies. |
| 401 | Missing/invalid/expired credentials: `{"detail":"Invalid credentials"}`. |
| 403 | Inactive account, or customer, restaurant owner or driver: `{"detail":"Forbidden"}`. |
| 422 | `top-menu-items` only: `limit` outside 1-100 or not an integer; `detail` array. |
| 500 | Missing, corrupt or invalid `orders.json`: plain-text `Internal Server Error`; nothing is written. |

The admin guard runs before `limit` validation (`401 → 403 → 422 → 500`).

Verification: `python -m pytest tests/test_report_service.py tests/test_reports_api.py -q`
covers the pure calculations (delivered vs cancelled vs in-progress, revenue and
quantity ties, renamed restaurants, deleted items, legacy orders, cent-exact
sums, empty input), the role matrix, `limit` validation, byte-for-byte unchanged
storage after report requests, storage failures, and the OpenAPI metadata.
