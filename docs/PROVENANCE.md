# AI Use and Provenance

## M3 route error-handling migration to domain errors (#163)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED; AI tool: Claude Code (Claude Opus 5.5).
- Artifacts: exception base classes in `app/services/customer_service.py`,
  `cart_service.py`, `catalog.py`, `checkout_service.py`, `order_service.py`,
  `menu_service.py`, `restaurant_service.py`, `app/repositories/cart_repo.py`
  and `customer_repo.py`; the route modules `orders.py`, `cart.py`,
  `customers.py`, `auth.py`, `menu.py` and `restaurants.py` in `app/routes/`.
- Purpose and influence: pure refactor. Each exception that every route mapped
  to one status with `str(exc)` now subclasses the #161 domain error for that
  status, and its hand-written `try/except` mapping was removed. Menu lookup
  errors now carry their detail at the raise site. Only the 401 mapping for
  `InvalidCredentialsError` remains, with a comment, because it needs the
  `WWW-Authenticate: Bearer` header. No status, body or header changed.
- Validation: `grep -c "except" app/routes/*.py` went from customers 4, cart 6,
  auth 2, orders 7, restaurants 2, menu 8 (others 0) to auth 1 and 0 elsewhere.
  The full strict Python suite passed 1393 tests before the change and after
  each of the six module migrations, with no test edited. Node passed 108
  frontend tests. `app.openapi()` dumped as sorted-key JSON was byte-identical
  before and after. A differential probe recorded 154 error responses (each
  exception every route caught, injected at the service call; unmapped
  exceptions; 34 real request flows) on the base and migrated trees. Status,
  body, content type and `WWW-Authenticate` were identical apart from the
  order timestamp. Unmapped errors stayed plain-text 500. Data-file and diff
  whitespace checks passed.
  Stacked re-check: applied on top of #151-#158 the change is identical, the
  full strict suite passed 1564 Python and 148 Node tests, and `app.openapi()`
  including the delivery and report routes is byte-identical before and after.
- Reference: [issue #163](https://github.com/DavidZ666/Food_delivery/issues/163).

## M3 reports page (#158)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED; AI tool: Claude Code (Claude Opus 5.5).
- Artifacts: `frontend/reports.html`, `frontend/js/reports-page.js`,
  `frontend/js/reports.js`, the Reports entry in `frontend/js/staff-links.js`,
  the report table rules in `frontend/css/styles.css`,
  `tests/frontend/reports.test.mjs`, the admin cases in
  `tests/frontend/staff-links.test.mjs` and the new `PAGES` entry in
  `tests/test_frontend_design.py`.
- Purpose and influence: show administrators the three read-only reports
  (revenue by restaurant, most-ordered items, orders by status) as captioned
  tables with column and row headers and per-table empty text. The page only
  formats and validates what the backend sends.
- Validation: `reports.test.mjs` failed first because `reports.js` did not
  exist, and two staff-link tests failed until admins got the Reports link.
  Afterwards the full strict Python suite passed 1348 tests and Node passed
  148 frontend tests. The report endpoints (#157) were not on this base, so a
  manual run as admin showed the API error in the live region; with `fetch`
  stubbed in the browser the tables rendered, the empty text appeared, and the
  page did not scroll sideways at 320 px. Owner and signed-out visitors saw
  their messages with no report requests. A separate Claude Code review agent
  found no defects in this page. Data-file and diff whitespace checks passed.
  Stacked re-check: with the #157 endpoints below it, the full strict suite
  passed 1564 Python and 148 Node tests, and in a browser acceptance run the
  three tables matched the report API values for the same data.
- Reference: [issue #158](https://github.com/DavidZ666/Food_delivery/issues/158).

## M3 management order board page (#142)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED; AI tool: Claude Code (Claude Opus 5.5).
- Artifacts: `frontend/manage-orders.html`, `frontend/js/manage-orders.js`,
  `frontend/js/order-board.js`, `frontend/js/staff-links.js`, the Staff tools
  section in `frontend/account.html` and `frontend/js/account.js`, the order
  board rules in `frontend/css/styles.css`, `tests/frontend/order-board.test.mjs`,
  `tests/frontend/staff-links.test.mjs`, the M3 order case in
  `tests/frontend/orders.test.mjs` and the new `PAGES` entry in
  `tests/test_frontend_design.py`.
- Purpose and influence: give restaurant owners and admins a status-filtered
  order board with the next valid action and a two-step cancel, and link it
  from the account page. The page only chooses which buttons to show; the
  backend still enforces roles and transitions, and a 409 is announced before
  the list reloads.
- Validation: the two new Node test files failed first because the modules did
  not exist; the M3 `isOrder` case passed on the existing validator, so it
  needed no change. Afterwards the full strict Python suite passed 1347 tests
  and Node passed 127 frontend tests. A manual run against a local server with
  temporary data showed the signed-out message with no API calls, the staff
  message for a customer role, filtering, `placed` to `preparing`, the two-step
  cancel with "Keep order", a 409 announced for a stale card, and no horizontal
  scrolling at 320 px. The cancel route (#144) was not on this base yet, so a
  confirmed cancel was only seen announcing that error; the request path and
  body are covered by the Node tests. Data-file and diff whitespace checks
  passed.
  Stacked re-check: on top of #144-#157 the full strict suite passed 1563
  Python and 127 Node tests; in a browser acceptance run against the real
  backend an owner filtered the board, moved an order to `preparing` and
  `ready_for_pickup`, and confirmed a two-step cancel.
- Reference: [issue #142](https://github.com/DavidZ666/Food_delivery/issues/142).

## M3 report calculations and endpoints (#157)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED; AI tool: Claude Code (Claude Opus 5.5).
- Artifacts: `app/schemas/report.py`, `app/services/report_service.py`,
  `app/routes/reports.py`, the router registration in `app/main.py`,
  `tests/test_report_service.py`, `tests/test_reports_api.py`, and the
  "M3 reports (#157)" section of `docs/API_CONTRACT.md`.
- Purpose and influence: add admin-only, read-only revenue-by-restaurant,
  top-menu-item and order-status-count reports as pure functions over stored
  order snapshots, with cent-exact revenue sums, documented tie rules
  (value descending, then ID ascending) and snapshot names from the newest
  order, so live menu or restaurant changes never alter past figures.
- Validation: both new test files failed first at collection
  (`ModuleNotFoundError: No module named 'app.schemas.report'`); after the
  implementation they passed 36 tests. The full strict Python suite passed
  1382 tests and Node passed 108 frontend tests. A separate Claude Code review
  agent reran the suite and approved; its one judgement call (snapshot names
  from counted orders only) was changed to the issue's literal "newest order"
  rule. Data-file and diff whitespace checks passed.
- Reference: [issue #157](https://github.com/DavidZ666/Food_delivery/issues/157).

## M3 delivery pickup, completion and cancellation (#153)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED; AI tool: Claude Code (Claude Opus 5.5).
- Artifacts: `advance_delivery` and `cancel_delivery` in
  `app/services/delivery_service.py`, the two new routes in
  `app/routes/deliveries.py`, `DeliveryStatusUpdate` in
  `app/schemas/delivery.py`, the delivered-delivery rule in `_validate_records`
  of `app/repositories/order_repo.py`, `tests/test_delivery_progress.py`, two
  new storage faults in `tests/test_delivery_storage.py`, and the "Delivery
  progress and cancellation (#153)" section and storage-table row of
  `docs/API_CONTRACT.md`.
- Purpose and influence: let the assigned driver or an admin pick up and
  complete a delivery, moving the order in the same atomic order-file write,
  and let admins cancel before pickup so the order can be re-dispatched. The
  driver ownership check runs inside the transaction and precedes the 409.
  Storage now also rejects a delivered delivery on an undelivered order.
- Validation: the new test file first failed with `62 failed` (routes
  missing), then `62 passed` after implementation; the two new storage faults
  failed (`2 failed, 60 passed`) before the repository rule and passed after.
  The full strict Python suite passed 1479 tests and Node passed 108 frontend
  tests. `git diff --check` and `git diff --exit-code -- data/` were clean.
- Reference: [issue #153](https://github.com/DavidZ666/Food_delivery/issues/153).

## M3 delivery dispatch endpoints (#151)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED; AI tool: Claude Code (Claude Opus 5.5).
- Artifacts: `app/routes/deliveries.py`, `app/services/delivery_service.py`,
  `DriverAssignment` and `DriverRead` in `app/schemas/delivery.py`, router
  registration in `app/main.py`, `tests/test_delivery_dispatch.py`, and the
  "Delivery dispatch API (#151)" section of `docs/API_CONTRACT.md`.
- Purpose and influence: add admin delivery creation, listing, driver listing
  and driver assignment, and driver reads of their own deliveries, on top of
  the embedded delivery storage from #150. Eligibility and assignability checks
  run inside the order-file transaction; the driver name is a snapshot.
- Validation: the new test file first failed at collection (missing
  `DriverRead`), then with schemas only `69 failed`; after implementation
  `69 passed`. The full strict Python suite passed 1415 tests and Node passed
  108 frontend tests. `git diff --check` and `git diff --exit-code -- data/`
  were clean.
- Reference: [issue #151](https://github.com/DavidZ666/Food_delivery/issues/151).

## M3 order cancellation endpoints (#144)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED; AI tool: Claude Code (Claude Opus 5.5).
- Artifacts: `POST /customers/{customer_id}/orders/{order_id}/cancel` in
  `app/routes/orders.py`, `POST /orders/{order_id}/cancel` in
  `app/routes/order_management.py`, `cancel_order_for_customer` and
  `cancel_order_for_management` in `app/services/order_service.py`,
  `tests/test_order_cancellation.py`, and the "Order cancellation (#144)"
  section of `docs/API_CONTRACT.md`.
- Purpose and influence: let a customer cancel their own `placed` order and
  management cancel `placed` or `preparing` orders through the #140 lifecycle
  table, checked and written in one `orders.json` transaction. Another
  customer's order returns the same 404 as reading it.
- Validation: the new test file was written first and failed before the routes
  existed (`45 failed`, unregistered routes returned 404). After the change
  `tests/test_order_cancellation.py` passed 47 tests, the full strict Python
  suite passed 1393 tests and Node passed 108 frontend tests. A separate Claude
  Code review agent reran the suite and reported no high-confidence issues.
  Data-file and diff whitespace checks passed.
- Reference: [issue #144](https://github.com/DavidZ666/Food_delivery/issues/144).

## M3 delivery-history guard and post-merge review fixes (#146, #149)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED; AI tool: Claude Code (Claude Opus 5.5).
- Artifacts: `_check_delivery_history` in `app/repositories/order_repo.py`, the
  blank restaurant-name check in `app/services/checkout_service.py`, the new
  cases in `tests/test_delivery_storage.py` and `tests/test_checkout.py`, the
  matching paragraphs of `docs/API_CONTRACT.md` and
  `docs/decisions/m3-orders-and-deliveries.md`, and the `Student` lines added to
  the #141, #147 and #150 entries. Also the conflict-resolution merges used to
  land PRs #179 and #178 after #180, and the `tests/test_order_management.py`
  change in commit `35ab03c`.
- Purpose and influence: act on AI review findings for PRs #178-#180. Stored
  deliveries can no longer be dropped or renumbered, so delivery IDs are never
  reallocated; a hand-edited blank restaurant name returns 409 at checkout
  instead of a 500; documentation now matches the code.
- Validation: the five new test cases failed on `main` before the fix
  (`5 failed, 4 passed` for `-k "cannot_be_removed or no_longer_orderable"`).
  After the fix the full strict Python suite passed 1346 tests and Node passed
  108 frontend tests. A separate Claude Code review agent reran the suite,
  reverse-applied only the `app/` changes and saw exactly those five cases fail.
  Data-file and diff whitespace checks passed. The merge resolutions for #179
  and #178 passed 1292 and 1341 tests before signing, and both PRs passed CI.
- Reference: [issue #146](https://github.com/DavidZ666/Food_delivery/issues/146),
  [issue #149](https://github.com/DavidZ666/Food_delivery/issues/149),
  [PR #178](https://github.com/DavidZ666/Food_delivery/pull/178),
  [PR #179](https://github.com/DavidZ666/Food_delivery/pull/179),
  [PR #180](https://github.com/DavidZ666/Food_delivery/pull/180).

## M3 management order API (#141)

- Student: Yihang Zhao (GitHub `DavidZ666`).
- Label: AI-GENERATED; AI tool: OpenAI Codex, requested by the repository user.
- Artifacts: `app/schemas/order.py`, `app/services/order_service.py`,
  `app/routes/order_management.py`, `app/main.py`, `tests/test_order_management.py`,
  and the management-order sections of `docs/API_CONTRACT.md`.
- Purpose and influence: expose management order listing, detail and progression
  using the existing management guard, snapshot conversion, domain errors and
  atomic lifecycle service. No customer cancellation or frontend changes.
- Validation: in an isolated checkout, 48 management API tests and the full
  strict Python suite (1272 tests) passed; Node passed 108 frontend tests.
  Tests execute the OpenAPI request examples through real checkout and status
  endpoints, verify customer-visible changes, authorization/validation ordering,
  and unchanged storage after conflicts and injected write failures. Data-file
  and diff whitespace checks passed. No manual browser review is claimed.
- Reference: [issue #141](https://github.com/DavidZ666/Food_delivery/issues/141).

## M3 restaurant-name snapshots and historical integrity (#147)

- Student: Yihang Zhao (GitHub `DavidZ666`).
- Label: AI-GENERATED; AI tool: OpenAI Codex, requested by the repository user.
- Artifacts: `app/schemas/order.py`, `app/services/checkout_service.py`, checkout
  OpenAPI description in `app/routes/orders.py`, `tests/test_order_history_integrity.py`,
  adjusted checkout/repository/retrieval/lifecycle tests, `docs/API_CONTRACT.md`,
  and the "Order snapshots" section of `docs/decisions/m3-orders-and-deliveries.md`.
- Purpose and influence: copy the restaurant name at checkout, keep legacy names
  null without backfilling, and verify whole-order stability after menu price
  changes, item deletion, restaurant renaming, address changes and deactivation.
- Validation: all eight new history tests failed on the unchanged base, detecting
  the missing snapshot/legacy response/OpenAPI field. After implementation the
  full strict Python suite passed 1235 tests and Node passed 108 frontend tests
  in an isolated checkout. Existing missing-restaurant checkout coverage verifies
  409 with unchanged cart/order storage. Lifecycle tests cover both absent and
  present name snapshots. Data and diff whitespace checks passed.
- Reference: [issue #147](https://github.com/DavidZ666/Food_delivery/issues/147).

## M3 embedded delivery model and atomic storage (#150)

- Student: Yihang Zhao (GitHub `DavidZ666`).
- Label: AI-GENERATED; AI tool: OpenAI Codex, requested by the repository user.
- Artifacts: shared timestamp and delivery schemas, the order schema and repository,
  shared public-order conversion and its checkout/lifecycle/read callers,
  `tests/test_delivery_storage.py`, adjusted order and checkout assertions,
  API metadata, API contract and the embedded-delivery decision record.
- Purpose and influence: embed deliveries in orders, validate cross-record
  consistency, allocate delivery IDs and change both states in one transaction,
  and derive a public summary without persisting it. No delivery endpoints or UI
  are introduced. Existing timestamp imports remain valid.
- Validation: 57 new delivery-storage tests; the full strict Python suite passed
  1281 tests and Node passed 108 frontend tests in an isolated checkout. Tests
  cover malformed storage returning 500 without writes, schema rules, old orders,
  latest-ID summaries, list replacement callbacks, unchanged snapshots, concurrent
  ID allocation and active-delivery contention, callback exceptions and injected
  atomic-replacement failures. Data-file and diff whitespace checks passed.
- Reference: [issue #150](https://github.com/DavidZ666/Food_delivery/issues/150).

## M3 order lifecycle and atomic order updates (#140)

- Student: Spencer Stephen (GitHub `SpencerS04`).
- Label: AI-GENERATED; AI tool: Claude Code (Claude Opus 5.5).
- Artifacts: `app/schemas/order.py` (lifecycle statuses, `OrderStatusChange`,
  `status_history` validation), `update_order` in
  `app/repositories/order_repo.py`, `app/services/order_lifecycle.py`, the
  initial history entry in `app/services/checkout_service.py`,
  `tests/test_order_lifecycle.py`, the updated expectations in
  `tests/test_order_repo.py` and `tests/test_checkout.py`,
  `docs/decisions/m3-orders-and-deliveries.md` and the M3 order lifecycle
  section of `docs/API_CONTRACT.md`.
- Purpose and influence: give later M3 order and delivery routes one transition
  table and one storage primitive. The status check runs inside the storage
  transaction, so conflicting concurrent changes cannot both succeed. Orders
  stored before M3 still load and are returned with a one-entry history.
- Validation: the strict pytest run passed 1224 tests, including all 108
  `(current, target, actor)` cases, snapshot-field and no-write failure cases,
  legacy normalization and a two-thread `Barrier` race in which exactly one
  change succeeds. Node passed 108 frontend tests. `git diff --exit-code data/`
  and `git diff --check` passed.
- Reference: [issue #140](https://github.com/DavidZ666/Food_delivery/issues/140).

## M3 domain error responses (#161)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED. Tool: OpenAI Codex.
- Artifacts: `app/core/errors.py`, `app/main.py`,
  `docs/decisions/error-handling.md`, and `tests/test_domain_errors.py`.
- Purpose and influence: provide a common HTTP mapping for errors raised by
  new services while preserving existing route responses and storage failures.
- Validation: before handler registration all five domain-response cases failed.
  After registration the full strict pytest run passed 1054 tests, Node passed
  100 frontend tests and Playwright passed 27 browser tests. The cases cover
  the JSON detail, built-in exception compatibility and plain-text 500 response.
- Reference: [issue #161](https://github.com/DavidZ666/Food_delivery/issues/161).

## M2 submission closeout (#102)

- Label: AI-GENERATED; AI tool: OpenAI Codex, requested by the repository user.
- Artifacts: `docs/milestones/M2.md`, README submission links, API contract heading
  and DELETE response clarification.
- Source: supplied "Milestone 2 - Integrated Core System" assignment PDF,
  particularly sections 7, 10, 11 and 12. The explicit submitted-version requirement
  is an M2 tag/release URL plus assessed SHA; the demo duration is 15 minutes.
- Influence: reconcile requirements with existing implementation, index tests and
  review evidence, document publication checks and correct outdated API prose.
- Validation: implementation baseline `ef11ab812a1a02213982b29548b87ad0d9602973`:
  1041 Python tests, 100 frontend tests and 27 browser tests passed; source data
  unchanged. The closeout changes documentation only.
- Limits: Project Board and lab Decision Receipts were reported complete by the
  user and excluded from this closeout. No lab participation, personal authorship,
  meeting date or teammate approval is fabricated. Publication follows review.

## Driver role and shared M3 fixtures (#139)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED. Tool: OpenAI Codex.
- Artifacts: the account schema and auth guards, README and API contract,
  `frontend/js/order-status.js`, its Node tests, and the account, guard,
  management, CLI and fixture tests in `tests/`.
- Purpose and influence: provision the driver role through the existing CLI,
  check its permissions, and supply isolated account and checkout factories
  and shared order status labels for subsequent M3 tasks.
- Validation: the driver CLI regression failed before the role was added.
  Strict pytest passed 1074 tests, Node passed 108 tests and Playwright passed
  27 browser tests. Repeated checkout tests covered fresh and reused accounts.
  `git diff --exit-code data/` passed.
- Reference: [issue #139](https://github.com/DavidZ666/Food_delivery/issues/139).

## M2 integration role coverage (#101)

- Label: AI-GENERATED; AI tool: OpenAI Codex, at the repository user's request.
- Artifact: `tests/test_m2_integration.py`.
- Purpose: finish the wrong-role API coverage for cart initialization/retrieval,
  adding, updating, removing, clearing, and checkout. The 28-case matrix covers
  restaurant owners and administrators targeting themselves or another customer.
- Implementation: register and log in through real API routes, seed valid carts,
  assign roles through the repository's administrative helper, and assert 403
  with byte-for-byte unchanged temporary storage. Each case also verifies that
  the same request succeeds for its owning customer. No auth guard is mocked.
- Validation: 33 M2 integration cases and 1032 full Python cases passed with
  `PYTHONWARNDEFAULTENCODING=1`; `git diff --check` and the source `data/` diff
  check passed. No frontend code changed; browser tests were not rerun here.
- Acceptance evidence: the M2 integration file covers the connected workflow,
  fresh-process persistence, shared-menu regression, and the new role matrix.
  Existing `test_cart_api.py`, `test_cart_add.py`, and `test_cart_edit.py` cover
  inactive accounts, credentials, ownership, quantities, and restaurant conflicts.
  `test_checkout.py` and `test_checkout_atomicity.py` cover live-menu revalidation
  and failed writes; `test_customer_profile.py` and `test_order_retrieval.py`
  cover profile/order access. These tests use temporary storage.
- Remaining delivery step: peer review and CI on the submitted PR before closing
  #101. This entry does not claim that review has occurred.

## Product lookup by ID review fixes (#131 review follow-up)

- Student: Zihan Tao (GitHub `freesialuo`), fixes on Trey Major's PR with his agreement.
- Label: AI-GENERATED; AI tool: Claude Code (Claude Opus 5.5).
- Scope: only the review fixes below. The original design (`product_repo.get_by_id`
  and `_validate_restaurant` in `menu_service`) is Trey's commit `a95c90a`.
- Artifacts: `tests/test_cart_service_architecture.py` (rewritten), formatting in
  `app/repositories/product_repo.py`, `app/services/menu_service.py` and the two
  M2 scrum files, the merge of `main`, and `catalog.find_menu_item` calling
  `product_repo.get_by_id`.
- Purpose and influence: the branch started before #128 moved the cart's menu
  lookup into `app/services/catalog.py`, so it conflicted with `main` and its
  mock-only test failed once merged. The merge keeps `main`'s `cart_service.py`
  and makes the lookup Trey changed (now in `catalog.find_menu_item`) use his
  `get_by_id`, so the helper has a real caller. The test now uses temp-dir
  data and checks `get_by_id` directly, that add to cart looks the product up
  by ID and stores the menu's name and price, and that missing or unavailable
  items are rejected without writing.
- Regression check: disabling the availability check in the cart service makes
  the new rejection test fail; the old mocked test passed with it disabled.
- Validation: 1013 Python tests passed with `PYTHONWARNDEFAULTENCODING=1`, 100
  frontend tests and 27 browser tests passed, `git diff --check` passed,
  representative data unchanged. Python tests also passed at every commit.
- Limits: the Team Receipt M2.3 entry for this improvement is Trey's to write
  (#100). The planning minutes date is still waiting on Trey.

## Cart reload after checkout, browser test cleanup (#129, #130 review follow-up)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED; AI tool: Claude Code (Claude Opus 5.5).
- Artifacts: `checkout()` in `frontend/js/cart.js`, three tests in
  `tests/frontend/checkout.test.mjs`, formatting in `tests/browser/fixtures.mjs`
  and `tests/browser/workflow.spec.mjs`, README.
- Purpose and influence: these are review notes from #129 and #130. When checkout saved the order but the
  cart reload after it failed, the status showed a generic cart error and the
  old cart stayed usable. Now the message gives the order number, and the cart
  controls stay disabled until Reload cart works. A 401/403 still signs the
  customer out of the cart. The #130 browser test files had misindented lines
  and no final newline, so those were fixed with no change in behaviour.
- TDD: the 3 new checkout tests (server error, network error, expired sign-in
  during the reload) failed before the change, then passed.
- Validation: 1004 Python tests passed with `PYTHONWARNDEFAULTENCODING=1`, 100
  frontend tests and 27 browser tests passed, `git diff --check` passed,
  representative data unchanged.

## Checkout and order views (#97)

- Student: Spencer Stephen (GitHub `SpencerS04`).
- Label: AI-GENERATED; AI tool: Claude Code (Claude Opus 5.5).
- Artifacts: `frontend/js/orders.js`, `frontend/js/order-view.js`,
  `frontend/js/orders-page.js`, `frontend/orders.html`, `checkout()` in
  `frontend/js/cart.js`, the checkout button and confirmation in
  `frontend/restaurant.html` and `frontend/js/cart-ui.js`, the Orders nav link on
  every page, order styles in `frontend/css/styles.css`,
  `tests/frontend/orders.test.mjs`, `tests/frontend/checkout.test.mjs`, the page
  lists in `tests/test_frontend.py`, `tests/test_frontend_design.py` and
  `tests/browser/layout.spec.mjs`, and the README.
- Purpose and influence: the backend could check out and return orders but the
  frontend had no way to start a checkout or see an order, so the M2 workflow
  stopped at the cart. Checkout reuses the cart controller's busy, 401/403 and
  404 resync handling from #96, and the order checks follow `isCart()`. All
  amounts shown come from the backend. A rejected checkout (409) keeps the cart
  on screen and says nothing changed.
- TDD: the 15 order helper tests failed before `orders.js` existed and the 8
  checkout tests failed before `checkout()` was added, then passed.
- Manual check: against a copy of `data/` in a temp folder, registered and signed
  in through the UI, added items (total $17.47), made one item unavailable in
  storage and saw "Checkout failed: Menu item is unavailable. Your cart was not
  changed." with the cart kept. After removing it and raising the other item's
  price, checkout showed the order at the new price ($14.98) and an empty cart.
  The orders list, `?id=1`, an unknown ID (404 "Order not found"), a bad ID, the
  signed-out view and a 320px width all worked. "Qty" was changed to "Quantity"
  because it looked underlined in our font.
- Validation: 991 Python tests passed with `PYTHONWARNDEFAULTENCODING=1`, 97
  frontend tests and 23 browser tests passed, `git diff --check` passed,
  representative data unchanged.
- Limits: the checkout error repeats the backend message, which doesn't say
  which item is unavailable. There are no Playwright tests for checkout yet
  (#98); the browser fixture would also need `carts.json` and `orders.json`.

## Shared menu item lookup (#127, #100 candidate 2)

- Student: Spencer Stephen (GitHub `SpencerS04`).
- Label: AI-GENERATED; AI tool: Claude Code (Claude Opus 5.5).
- Artifacts: `app/services/catalog.py`, `cart_service.add_item`,
  `checkout_service._current_item`, the error mapping in `app/routes/cart.py`
  and `app/routes/orders.py`, `tests/test_catalog.py`,
  `tests/test_m2_integration.py`, imports in `tests/test_cart_add.py` and
  `tests/test_product_identity_migration.py`, API contract and README.
- Weakness found during integration: checkout called `cart_service._menu_item`,
  a private cart helper, and cart and checkout each had their own
  `MenuItemUnavailableError` and their own copy of the "available and has a
  name" check. If someone changed one copy, add to cart and checkout could
  disagree about what can be ordered, and routes had to catch two different
  classes for the same error.
- Change: `catalog.py` owns the rule now. `find_menu_item` finds an item whose
  restaurant still exists (reading the repositories, so no other service's
  exceptions are needed) and `get_orderable_item` adds the availability, name
  and optional same-restaurant checks. Both services and both routes use it.
  `cart_service` no longer imports `menu_service` or `product_repo`. API
  responses are unchanged: add to cart still gives 404/409, and checkout still
  turns a missing item into 409 since it was already in the cart.
- Alternatives: putting the lookup in `menu_service` would keep cart and
  checkout catching `menu_service` exceptions, which is the coupling this is
  meant to remove. A full `DomainError` hierarchy with one exception handler
  (candidate 1) would touch every route and was too big for this PR.
- TDD and regression: `tests/test_catalog.py` (8 tests) failed before
  `catalog.py` existed, then passed. The regression test checks that add to cart
  and checkout both reject an unavailable item, a blank name, a deleted item and
  a deleted restaurant, and that nothing gets saved. Taking the blank-name check
  out of `catalog.py` makes it fail. The two copies still matched before this
  change (the new tests pass on `main` too), so it guards against them drifting
  apart, not a bug that already happened. `tests/test_m2_integration.py` also
  runs the whole register to order workflow with a price change and a restart (#101).
- Validation: 999 Python tests passed with `PYTHONWARNDEFAULTENCODING=1`, 60
  frontend tests passed, `git diff --check` passed, representative data unchanged.
- Limits: only the menu item lookup moved. Checkout still uses
  `cart_service.CartNotFoundError` and `CartTotalError`, and routes still map
  errors to HTTP by hand (candidate 1).

## Account UI (#95)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED; AI tool: Claude.
- Artifacts: `frontend/register.html`, `sign-in.html`, `account.html` and their
  scripts, `js/session.js`, `js/account-form.js`, 401/403 handling in
  `js/api.js`, the Account navigation link, button styles, and the node,
  pytest and browser tests for them; README and API contract.
- Purpose and influence: the customer workflow had no way to register, sign in
  or edit a profile from the browser. Pages reuse the existing request helper,
  field-error display and design tokens.
- Validation: 986 Python tests passed in strict-encoding mode, 60 frontend
  tests and 23 browser tests passed; representative data unchanged.
- References: [autocomplete values](https://developer.mozilla.org/docs/Web/HTML/Attributes/autocomplete),
  [sessionStorage](https://developer.mozilla.org/docs/Web/API/Window/sessionStorage).

## Role command (#123)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED; AI tool: Claude.
- Artifacts: `scripts/set_role.py`, `customer_repo.set_role`,
  `tests/test_set_role.py`, README and API contract.
- Purpose and influence: management writes need a restaurant owner or admin,
  but registration only creates customers. The command sets the role of a
  registered account, so no credential is committed.
- Validation: 966 Python tests passed in strict-encoding mode;
  representative data unchanged.

## Locale-independent test text I/O (#69)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED; AI tool: Claude Opus.
- Artifacts: explicit UTF-8 test file/subprocess I/O, `pytest.ini`, CI and README.
- Purpose and influence: storage writes UTF-8 but tests read with the locale
  default, so `Updated Café` decoded as mojibake on cp936/cp1252 Windows.
  PEP 597 `EncodingWarning`s are now errors in CI to prevent recurrence.
- TDD: the target test failed under cp936; with `PYTHONWARNDEFAULTENCODING=1`
  the suite produced 7 failures and 426 errors, then passed after the fix.
- Validation: 521 Python tests passed with one Windows skip in default, UTF-8
  and strict-encoding modes; representative data unchanged.
- References: [PEP 597](https://peps.python.org/pep-0597/),
  [opt-in EncodingWarning](https://docs.python.org/3/library/io.html#io-encoding-warning).

## PR #112 accessibility review

- Label: AI-GENERATED; AI tool: OpenAI Codex.
- Artifacts: control borders in `frontend/css/styles.css` and browser contrast
  regressions in `tests/browser/layout.spec.mjs`.
- Finding: the decorative border token gave empty inputs only 1.51:1 contrast
  in light mode and 1.40:1 in dark mode. Controls now use the existing muted
  text color for their border, preserving the decorative separators.
- Validation: both browser regressions failed before the fix; they check the
  rendered control boundaries against adjacent backgrounds in both schemes.
  After the fix: 553 Python tests passed (1 Windows skip), 30 frontend tests
  and 20 browser tests passed; `git diff --check` passed.
- Reference: [WCAG 2.2 non-text contrast](https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast)
  (official guidance retrieved through Exa).

## Frontend visual design (#111)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED; AI tool: Claude Opus.
- Artifacts: `frontend/css/styles.css`, shared page header and search hero in
  the five pages, self-hosted Bricolage Grotesque (OFL) in `frontend/fonts/`,
  `tests/test_frontend_design.py`, `tests/browser/layout.spec.mjs` and README.
- Purpose and influence: replace placeholder M1 styling with one accessible
  design system (tokens, light/dark schemes, shared navigation) for M2 views.
  Existing IDs, labels, accessible names and JavaScript behavior are unchanged.
- TDD: 29 Python and 5 browser design tests failed before implementation, then
  passed; design was reviewed from light/dark desktop and mobile screenshots.
- Validation: 553 Python tests (1 Windows skip), 30 frontend tests and 18
  browser tests passed; representative data unchanged.
- References: [WCAG 2.2 contrast minimum](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html),
  [prefers-color-scheme](https://developer.mozilla.org/docs/Web/CSS/@media/prefers-color-scheme),
  [Bricolage Grotesque](https://github.com/ateliertriay/bricolage).

## Checkout integrity review (#120)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED; AI tools: Claude Opus, OpenAI Codex.
- Artifacts: `product_repo`, `json_store`, `cart_repo`, `order_repo`,
  `checkout_service`; checkout, storage, migration and API regressions;
  API contract, JSON write decision, README.
- Influence: Claude supplied the initial persistent product sequence and shared
  cart locking. OpenAI Codex review amendments seed a missing counter from live
  products and legacy cart/order references, and commit cart consumption with
  the order in one atomic receipt write instead of clearing and restoring carts.
  Repository reads apply receipts coherently; public response shapes stay unchanged.
- Regression evidence: failing tests exposed deleted-ID reuse, checkout/edit
  races, failed cart restoration and missing-counter migration gaps. Targeted
  regressions passed after the amendments. Replaying six original-branch cases
  produced five failures (ID reuse, duplicate consumption, set/remove races).
- Validation: `python -X utf8 -m pytest tests -q --strict-config --strict-markers`
  passed 848 tests with one Windows skip. Eight event-synchronized race cases
  passed all 20 repeated runs; `node --test "tests/frontend/*.test.mjs"` passed
  30 tests. `git diff --check` passed; committed sample data is unchanged.
- The additional `-X warn_default_encoding -W error::EncodingWarning` audit
  fails on existing test I/O without explicit encodings (including the shared
  `tests/conftest.py` fixture, reproduced on the untouched checkout branch).
  Encoding cleanup and browser tests are outside this P1-only change.
- Limits: preserve the product counter with backups; historical IDs absent from
  all pre-migration files are unrecoverable. Use repository cart access and back
  up carts/orders together. One process only; directory power-loss limits remain.
- References (retrieved with Exa): [threading.RLock](https://docs.python.org/3/library/threading.html#rlock-objects),
  [os.replace](https://docs.python.org/3/library/os.html#os.replace).

## Cart numeric range review (#115, #116)

- Label: AI-GENERATED; AI tool: OpenAI Codex.
- Artifacts: cart repository, service and routes; add/edit regression tests;
  API contract.
- Change: reject nonfinite or overflowing totals before saving cart mutations.
- Validation: six regressions failed before the fix; the cart-update branch
  passed 723 Python tests with one existing Windows skip afterwards.
- References (retrieved with Exa): [Python finite-number checks](https://docs.python.org/3/library/math.html#math.isfinite),
  [JSON numeric serialization](https://docs.python.org/3/library/json.html#json.dump).

## Checkout review correction (#120)

- Label: AI-GENERATED; AI tool: OpenAI Codex.
- Artifacts: `app/services/checkout_service.py`, `tests/test_checkout.py`.
- Change: reload the active account and delivery address after waiting for the
  checkout lock, so queued requests honor completed account changes.
- Validation: both queued-checkout regressions failed before the fix; the full
  Python suite passed (794 tests, one Windows skip) with the cart fixes included.
- Reference (retrieved through Exa): [Python lock context managers](https://docs.python.org/3/library/threading.html#using-locks-conditions-and-semaphores-in-the-with-statement).

## Order retrieval (#92)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED; AI tool: Claude Opus.
- Artifacts: `app/services/order_service.py`, order read routes in
  `app/routes/orders.py`, `tests/test_order_retrieval.py`, API contract and README.
- Purpose and influence: let customers list and read their stored order
  snapshots (administrators any customer's) with ownership checks that do not
  reveal other customers' order IDs.
- TDD: all 31 new tests failed against an interface stub and missing routes,
  then passed.
- Validation: 817 Python tests passed with one Windows skip; order and checkout
  tests passed 3/3 runs without UTF-8 mode; 30 frontend tests passed;
  representative data unchanged.
- References: [FastAPI path parameter validation](https://fastapi.tiangolo.com/tutorial/path-params-numeric-validations/),
  [response models](https://fastapi.tiangolo.com/tutorial/response-model/).

## Checkout (#90)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED; AI tool: Claude Opus.
- Artifacts: `app/services/checkout_service.py`, `app/routes/orders.py`,
  `cart_repo.clear_if_unchanged`, `tests/test_checkout.py`, API contract and README.
- Purpose and influence: revalidate the cart against the current menu, save a
  placed order snapshot, then clear the cart only if unchanged. Checkouts are
  serialized per process so one cart cannot become two orders.
- TDD: all 22 new tests failed against an interface stub, then passed; review
  added a failing check that a kept cart logs a warning, then the warning.
- Validation: 786 Python tests passed with one Windows skip; checkout and cart
  tests passed 5/5 runs without UTF-8 mode; 30 frontend tests passed;
  representative data unchanged.
- References: [threading.Lock](https://docs.python.org/3/library/threading.html#lock-objects),
  [FastAPI response status codes](https://fastapi.tiangolo.com/tutorial/response-status-code/).

## Update, remove and clear the cart (#86)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED; AI tool: Claude Opus.
- Artifacts: cart repository transaction helper (`_change_items`) with
  `set_quantity`, `remove_item` and `clear`; cart service and routes;
  `tests/test_cart_edit.py`; API contract and README.
- Purpose and influence: let customers change quantities, remove items and clear
  the cart. Emptying the cart releases its restaurant binding. `add_item` now
  shares the same transaction helper.
- TDD: all 37 new tests failed before implementation (missing service functions
  and routes), then passed.
- Validation: 717 Python tests passed with one Windows skip. The cart test files
  also pass without UTF-8 mode, all 30 frontend tests pass, and representative
  data is unchanged.
- References: [FastAPI path parameter validation](https://fastapi.tiangolo.com/tutorial/path-params-numeric-validations/),
  [Pydantic strict mode](https://docs.pydantic.dev/latest/concepts/strict_mode/).

## Add to cart (#84)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED; AI tool: Claude Opus.
- Artifacts: `cart_repo.add_item`, `cart_service.add_item`, POST
  `/customers/{customer_id}/cart/items`, `tests/test_cart_add.py`, API contract and README.
- Purpose and influence: let active customers add available menu items with
  menu-sourced prices, quantity aggregation and the single-restaurant rule
  enforced inside the storage transaction.
- TDD: 35 new tests failed against interface stubs (`NotImplementedError`, missing
  route), then passed.
- Validation: 680 Python tests passed with one Windows skip; cart tests also
  passed without UTF-8 mode; 30 frontend tests passed; representative data unchanged.
- References: [FastAPI request body](https://fastapi.tiangolo.com/tutorial/body/),
  [Pydantic strict mode](https://docs.pydantic.dev/latest/concepts/strict_mode/).

## Active cart endpoints (#82)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED; AI tool: Claude Opus.
- Artifacts: `app/services/cart_service.py`, `app/routes/cart.py`, router
  registration, `tests/test_cart_api.py`, API contract and README.
- Purpose and influence: let an active customer create or retrieve their single
  active cart with backend-calculated totals, guarded by customer ownership.
- TDD: all 36 new tests failed against an interface stub and missing routes,
  then passed after implementation.
- Validation: 645 Python tests passed with one Windows skip; 30 frontend tests
  passed; representative data unchanged.
- References: [FastAPI response status code](https://fastapi.tiangolo.com/advanced/response-change-status-code/),
  [path operation dependencies](https://fastapi.tiangolo.com/tutorial/dependencies/dependencies-in-path-operation-decorators/).

## Customer profile and deactivation (#75)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED; AI tool: Claude Opus.
- Artifacts: profile service functions and routes, `require_account_access`,
  `tests/test_customer_profile.py`, API contract and README.
- Purpose and influence: let accounts read, update and deactivate themselves
  (administrators any account) and provide shared active-customer validation.
- TDD: 42 new tests failed before implementation, then passed; one check-order
  test was added afterwards to lock the documented 401/403/422 order.
- Validation: 609 Python tests passed with one Windows skip; representative
  data unchanged.
- References: [FastAPI path operation dependencies](https://fastapi.tiangolo.com/tutorial/dependencies/dependencies-in-path-operation-decorators/),
  [Pydantic exclude_unset](https://docs.pydantic.dev/latest/concepts/serialization/#exclude_unset).

## Restaurant and menu write authorization (#78)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED; AI tool: Claude Opus.
- Artifacts: guarded restaurant/menu write routes, OpenAPI 401/403 metadata,
  frontend bearer header and sign-in message, `tests/test_management_auth.py`,
  authorized Python/browser fixtures, API contract and README.
- Purpose and influence: require `restaurant_owner` or `admin` credentials for
  the five management writes while keeping browsing public.
- TDD: 30 new API tests, 3 frontend tests and 2 browser write tests failed
  before implementation, then passed.
- Validation: 610 Python tests (1 Windows skip), 34 frontend tests and 13
  browser tests passed; representative data unchanged.
- References: [FastAPI path operation dependencies](https://fastapi.tiangolo.com/tutorial/dependencies/dependencies-in-path-operation-decorators/),
  [Playwright API testing](https://playwright.dev/docs/api-testing).

## Authentication and role guards (#77)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED; AI tool: OpenAI Codex.
- Artifacts: `app/core/auth.py`, `tests/test_auth_guards.py`, README and API contract.
- Purpose and influence: implement reusable bearer authentication, current
  account-state validation, explicit role checks and customer ownership checks.
- TDD: existing customer/auth/cart baseline passed 110 tests; the new guard
  suite produced 37 failures against interface stubs, then passed all 39 tests
  after implementation. Tests use isolated storage and a test-only application.
- Validation: 566 Python tests passed with one Windows skip (POSIX permissions),
  including all 45 guard tests after adding wrong-scheme and unknown-role cases
  from review. All 30 frontend tests passed.
  Representative data unchanged; `git diff --check` passed. Browser tests were
  not run for this backend dependency change.
- References (retrieved through Exa):
  [FastAPI HTTPBearer](https://fastapi.tiangolo.com/reference/security/#fastapi.security.HTTPBearer),
  [current-user dependencies](https://fastapi.tiangolo.com/tutorial/security/get-current-user/),
  [dependency composition](https://fastapi.tiangolo.com/reference/dependencies/).

## Serialize JSON reads with writes (#117)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED; AI tool: Claude Opus.
- Artifacts: `app/repositories/json_store.py`, `tests/test_json_writes.py`,
  API contract and README.
- Purpose and influence: reads now share the storage lock (reentrant), so a
  write never replaces a file another thread has open. Windows rejects that
  replacement with `PermissionError`; found by concurrent cart tests in #86.
- TDD: the deterministic in-progress-read test failed in UTF-8 and locale modes,
  and the read/write stress test failed intermittently on Windows; both passed
  after the fix (storage tests 5/5 runs without UTF-8 mode).
- Validation: 523 Python tests passed with one Windows skip; representative
  data unchanged.
- References: [os.replace](https://docs.python.org/3/library/os.html#os.replace),
  [threading.RLock](https://docs.python.org/3/library/threading.html#rlock-objects).

## Order schemas and repository (#89)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED; AI tool: Claude Opus.
- Artifacts: `app/schemas/order.py`, `app/repositories/order_repo.py`,
  `data/orders.json`, `tests/test_order_repo.py`, API contract and README.
- Purpose and influence: define the order snapshot and checkout/order contract
  for #90 and #92, and persist append-only orders with stable IDs and
  malformed-storage rejection.
- TDD: all 47 new tests failed against interface stubs, then passed.
- Validation: 568 Python tests passed with one Windows skip (order tests also
  without UTF-8 mode); 30 frontend tests passed; representative data unchanged
  apart from the new empty `data/orders.json`.
- References: [Pydantic validators](https://docs.pydantic.dev/latest/concepts/validators/),
  [strict mode](https://docs.pydantic.dev/latest/concepts/strict_mode/),
  [datetime.fromisoformat](https://docs.python.org/3/library/datetime.html#datetime.datetime.fromisoformat).

## Cart schemas and repository (#81)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED; AI tool: Claude Opus.
- Artifacts: cart schemas, cart repository, `data/carts.json`,
  `tests/test_cart_repo.py`, API contract and README.
- Purpose and influence: define the cart contract and calculation rules and
  persist one active cart per customer with stable IDs and malformed-storage
  rejection.
- Validation: 489 Python tests passed; representative data unchanged.
- References: [Pydantic computed fields](https://docs.pydantic.dev/latest/concepts/fields/#the-computed_field-decorator),
  [strict mode](https://docs.pydantic.dev/latest/concepts/strict_mode/).

## Customer/auth schemas and repository (#72)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED; AI tools: Claude Opus, OpenAI Codex.
- Artifacts: customer/auth schemas, customer repository, `data/customers.json`,
  `tests/test_customer_repo.py`, API contract and README.
- Purpose and influence: define the M2 customer/auth contract and persistent
  accounts with stable IDs, unique emails and malformed-storage rejection;
  review fixes enforce stored-field validation and normalized updates.
- Validation: 448 Python tests and 30 frontend tests passed, including review
  regressions; representative data unchanged.
- References: [Pydantic string constraints](https://docs.pydantic.dev/latest/api/types/#pydantic.types.StringConstraints),
  [strict validation](https://docs.pydantic.dev/latest/concepts/strict_mode/),
  [FastAPI OAuth2 token response](https://fastapi.tiangolo.com/tutorial/security/simple-oauth2/).

## Reject non-array read storage (#11)

- Student: Yihang Zhao (GitHub `DavidZ666`).
- Label: AI-GENERATED.
- AI tool: OpenAI Codex.
- Artifacts: repository read helper and callers, storage-shape API/browser
  regressions, updated API contract and existing contract regression.
- Purpose and influence: prevent non-array JSON from becoming a misleading
  empty list or resource-not-found response. Preserve valid empty arrays.
- Validation: 408 Python tests, 30 frontend tests and 13 real Chrome browser
  tests passed with isolated data; representative data stayed unchanged.
- Scope: top-level collection shape only, not complete per-record validation.


## Menu deletion transaction (#62)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED; AI tool: OpenAI Codex.
- Artifacts: Issue #62, menu deletion layers, `json_store.py`, deletion transaction
  tests, README and storage/API/acceptance documentation.
- Purpose and influence: identify the deletion race, reuse the shared transaction
  and remove the obsolete write path; test mixed writes and failure cleanup/retry.
- Validation: 379 Python, 30 Node and 11 browser tests passed; representative
  data unchanged; `git diff --check` passed.
- Reference: [Python atomic file replacement](https://docs.python.org/3/library/os.html#os.replace).

## Menu update transaction (#48)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED; AI tool: OpenAI Codex.
- Artifacts: menu repository/service/route, update transaction/persistence tests,
  README, API contract, write decision and acceptance docs.
- Purpose and influence: serialize menu updates with creation, share stored
  product validation and test concurrent partial updates and failed-write cleanup.
- Validation: 374 Python, 30 Node and 11 browser tests passed; representative
  data unchanged; `git diff --check` passed.
- Reference: [Python locks and context managers](https://docs.python.org/3/library/threading.html#using-locks-conditions-and-semaphores-in-the-with-statement).

## Menu creation transaction (#46)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED; AI tool: OpenAI Codex.
- Artifacts: menu route/service/repository, `tests/test_menu_creation.py`,
  `tests/test_api_contract.py`, README, API contract, write decision and acceptance docs.
- Purpose and influence: reuse the shared transaction for product ID allocation
  and creation; validate stored products and add concurrency/failure regressions.
- Validation: 369 Python, 30 Node and 11 browser tests passed; representative
  data unchanged; `git diff --check` passed.
- References: [Pydantic validation](https://docs.pydantic.dev/latest/concepts/type_adapter/),
  [Python file replacement](https://docs.python.org/3/library/os.html#os.replace).

## Menu creation persistence acceptance (#47)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED; AI tool: OpenAI Codex.
- Artifacts: `tests/test_menu_creation_persistence.py`, README and API documentation.
- Purpose and influence: verify unmodified new items, defaults, ownership,
  metadata and subsequent ID allocation across a fresh Python process.
- Validation: 412 Python, 30 Node and 13 browser tests passed; representative
  data unchanged; `git diff --check` passed.
- Reference: [Python subprocess](https://docs.python.org/3/library/subprocess.html#subprocess.run).

## Menu update persistence acceptance (#49)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED; AI tool: OpenAI Codex.
- Artifacts: `tests/test_menu_update_persistence.py`, `README.md`.
- Purpose and influence: add isolated restart, ownership, rejected-request and
  write-failure/retry tests; document the tested contract and concurrency limit.
- Validation: 336 Python, 30 Node and 11 browser tests passed; representative
  data unchanged; `git diff --check` passed.
- Reference: [pytest monkeypatch](https://docs.pytest.org/en/stable/how-to/monkeypatch.html).

## Storage contract review fix (PR #59)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED; AI tool: OpenAI Codex.
- Artifacts: `app/core/api_contract.py`, `docs/API_CONTRACT.md`,
  `tests/test_api_contract.py`.
- Purpose and influence: correct storage-validation guarantees and cover missing
  files, malformed JSON and existing menu-validation limits with isolated tests.
- Validation: 324 Python and 30 Node tests passed; representative data unchanged;
  `git diff --check` passed.
- Reference: [FastAPI additional responses](https://fastapi.tiangolo.com/advanced/additional-responses/).

## M1 API contract and OpenAPI (#27)

- Student: Yihang Zhao (GitHub `DavidZ666`).
- Label: AI-GENERATED.
- AI tool: OpenAI Codex.
- Artifacts: `docs/API_CONTRACT.md`, route metadata, `app/core/api_contract.py`,
  `app/schemas/health.py`, `app/main.py`, `tests/test_api_contract.py`, README.
- Purpose and influence: document the implemented M1 contract and limitations,
  add executable request/response/error examples, preserve literal null values
  in published examples, and test them against isolated runtime behavior.
- Existing mutation, search, ID and ownership semantics are preserved.
- Validation: 303 Python tests (including 40 contract cases), 30 Node tests,
  and 11 actual Chrome browser tests passed locally. Representative data is
  unchanged. PR creation and team agreement remain with the student and reviewers.


## Browsing review fixes (PR #58)

- Student(s): Zihan Tao (GitHub `freesialuo`)
- Artifacts: `app/main.py`, `frontend/js/restaurants.js`, related API/browser
  regression tests, and `README.md`.
- Label: AI-GENERATED
- AI tool: OpenAI Codex
- Purpose and influence: Safely encode nonfinite validation inputs in 422
  responses and restore submitted search filters after reload or browser back.
- Validation: 263 pytest, 30 Node.js and 11 browser tests passed; representative
  data remained unchanged; `git diff --check` passed.
- References: [FastAPI error handlers](https://fastapi.tiangolo.com/tutorial/handling-errors/),
  [JSON encoding](https://fastapi.tiangolo.com/reference/encoders/),
  [History API](https://developer.mozilla.org/en-US/docs/Web/API/History_API),
  [navigation event order](https://developer.mozilla.org/en-US/docs/Web/API/Window/popstate_event#when_popstate_is_sent).

## Customer browsing and M1 acceptance (#29, #33, #41, #42)

- Student: Yihang Zhao (GitHub `DavidZ666`).
- Label: AI-GENERATED, with initial homepage/list changes applied by the student.
- AI tool: OpenAI Codex.
- Artifacts: browsing pages and scripts, menu validation/OpenAPI corrections,
  browser/API acceptance tests, CI integration and acceptance documentation.
- Purpose: connect the actual API to restaurant discovery, details and menu-item
  views; verify management, error cases and restart persistence using isolated data.
- Existing restaurant create/edit forms are reused from PRs #55/#57.
- Validation and limitations: isolated API/browser acceptance tests; independent review
  and merge evidence must not be inferred from AI-generated checks.


## Restaurant edit request handling (#51, PR #57)

- Student(s): Zihan Tao (GitHub `freesialuo`)
- Artifact: `frontend/js/edit-restaurant.js`;
  `tests/frontend/edit-restaurant.test.mjs`; `docs/PROVENANCE.md`
- Label: AI-GENERATED
- AI tool: OpenAI Codex
- Purpose and influence: Lock selection and inputs during saves, ignore loads
  after clearing the selection, and add page-level regression tests.
- Validation: 232 pytest and 30 Node.js tests passed; regression tests cover
  delayed loads, save locking, and rejected edits; `git diff --check` passed.
- Reference: [Node.js test mocks](https://nodejs.org/docs/latest-v22.x/api/test.html#mocking).

## Restaurant update form (#51)

- Student(s): Spencer Stephen (GitHub `SpencerS04`)
- Artifact: `frontend/edit-restaurant.html`, `frontend/js/edit-restaurant.js`,
  `frontend/js/form-ui.js`, `frontend/js/restaurant-form.js`, small changes to
  the create page and home page, `tests/test_frontend.py`, `tests/frontend/`,
  `README.md`
- Label: AI-GENERATED
- AI tool: Claude Code (Claude Opus 5.5)
- Purpose: Edit form for existing restaurants (#51, part of #32).
- Influence: Wrote the edit page and the logic that only sends changed fields
  in the PATCH (cleared optional fields get sent as null). Moved the status and
  error display code into `form-ui.js` so both forms use it. Also wrote the
  tests and README section.
- Validation: 232 pytest and 22 node tests passed locally. Tried it in the
  browser on a copy of the data: edited a restaurant, checked only the changed
  fields were sent, restarted the server and the changes were still there.
  Also tried no changes, a blank name, unknown/invalid IDs and a fake 422, and
  made sure the create form still worked.

## Response body failure handling (#55)

- Student(s): Zihan Tao GitHub `freesialuo`
- Artifact: `frontend/js/api.js`; `tests/frontend/api.test.mjs`;
  `docs/PROVENANCE.md`
- Label: AI-GENERATED
- AI tool: OpenAI Codex
- Purpose and influence: Convert interrupted response-body reads into
  `ApiError` so forms show failure feedback; add regression tests.
- Validation: 201 pytest and 16 Node.js tests passed, including interrupted
  bodies for HTTP 201, 422 and 500; `git diff --check` passed.
- Reference: [Fetch response handling](https://developer.mozilla.org/en-US/docs/Web/API/Fetch_API/Using_Fetch#handling_the_response).

## Frontend skeleton and restaurant creation form (#50)

- Student(s): Spencer Stephen (GitHub `SpencerS04`)
- Artifact: `app/main.py`, `frontend/`, `tests/test_frontend.py`,
  `tests/frontend/`, `.github/workflows/ci.yml`, `README.md`
- Label: AI-GENERATED
- AI tool: Claude Code (Claude Opus 5.5)
- Purpose: Get a basic frontend going and build the create restaurant form
  (#50, part of #32).
- Influence: Wrote the StaticFiles setup in `main.py`, the API helper, the
  create form, the python and node tests, and the CI step for the node tests.
  We serve the frontend from FastAPI so there's no second server and no CORS
  setup.
- Validation: 201 pytest and 13 node tests passed locally. Tried the form in
  the browser on a copy of the data: created a restaurant, restarted and it
  was still there, and checked blank fields, a fake 422 and a network error
  all showed messages.
- References: [FastAPI static files](https://fastapi.tiangolo.com/tutorial/static-files/),
  [Node.js test runner](https://nodejs.org/api/test.html)

## Restaurant creation and persistent writes (#24, #25)

- Student(s): Zihan Tao GitHub `freesialuo`
- Artifact: `app/{routes,services,repositories,schemas}/`,
  `tests/test_restaurant_creation.py`, `tests/test_json_writes.py`, `README.md`,
  `docs/decisions/json-writes.md`, `docs/PROVENANCE.md`
- Label: AI-GENERATED
- AI tool: OpenAI Codex
- Purpose and influence: Implement validated restaurant creation, serialized
  atomic JSON transactions, isolated tests and API/design documentation.
- Validation: Full pytest suite on Python 3.14.7, including fresh-process
  persistence, concurrent creation and write-failure cases; `git diff --check`.
- Integration with name search (#22): OpenAI Codex resolved the service,
  README and provenance conflicts while retaining both features and records.
  Added a create-then-search regression test; 121 tests passed on Python 3.14.7
  and `git diff --check` passed.
- References: [FastAPI request bodies](https://fastapi.tiangolo.com/tutorial/body/),
  [response status codes](https://fastapi.tiangolo.com/tutorial/response-status-code/),
  [Python temporary files](https://docs.python.org/3/library/tempfile.html),
  [os.replace](https://docs.python.org/3/library/os.html#os.replace).

## Restaurant name search

- Student(s): Zihan Tao GitHub `freesialuo`
- Artifact: `app/routes/restaurants.py`; `app/services/restaurant_service.py`;
  `tests/test_restaurant_search.py`; `README.md`; `docs/PROVENANCE.md`
- Label: AI-GENERATED
- AI tool: OpenAI Codex
- Purpose: Implement restaurant name search for #19.
- Influence: Generated optional query handling, case-insensitive substring
  matching, isolated tests, OpenAPI descriptions and documentation.
- Validation: 30 tests passed on Python 3.14.7, covering search behavior,
  unchanged storage, storage errors and OpenAPI. The diff passed whitespace
  checks.
- Commit: `6e08e718bf63324d5e0781143eee4531883e214f`
- References: [FastAPI query parameters](https://fastapi.tiangolo.com/tutorial/query-params-str-validations/),
  [parameter reference](https://fastapi.tiangolo.com/reference/parameters/),
  [response models](https://fastapi.tiangolo.com/tutorial/response-model/).

## Restaurant menu browsing

- Student(s): Zihan Tao GitHub `freesialuo`
- Artifact: `app/main.py`; `app/routes/menu.py`; `app/services/menu_service.py`;
  `app/repositories/product_repo.py`; `app/schemas/menu.py`;
  `tests/test_menu.py`; `README.md`; `docs/PROVENANCE.md`
- Label: AI-GENERATED
- AI tool: OpenAI Codex
- Purpose: Implement restaurant menu and menu-item reads for #20.
- Influence: Generated the API contract, layered implementation, isolated tests
  and documentation; reused stored product fields and restaurant relationships.
- Validation: 37 tests passed on Python 3.14.7, including resource errors,
  ownership, storage failures, unchanged files and OpenAPI. Whitespace checks
  passed.
- References: [FastAPI additional responses](https://fastapi.tiangolo.com/advanced/additional-responses/),
  [response models](https://fastapi.tiangolo.com/tutorial/response-model/),
  [path operations](https://fastapi.tiangolo.com/reference/fastapi/).

## CI test reports

- Student(s): Zihan Tao GitHub `freesialuo`
- Artifact: `.github/workflows/ci.yml`; `docs/PROVENANCE.md`
- Label: AI-GENERATED
- AI tool: OpenAI Codex
- Purpose: Improve automated test reporting.
- Influence: Generated pytest validation, JUnit report upload, dependency caching,
  a job timeout and provenance documentation.
- Validation: 11 tests passed on Python 3.14.3; verified JUnit output, workflow
  YAML and the diff.
- PR: #15

## Test result summaries

- Student(s): Zihan Tao GitHub `freesialuo`
- Artifact: `scripts/summarize_tests.py`; `tests/test_test_summary.py`;
  `.github/workflows/ci.yml`; `README.md`; `docs/PROVENANCE.md`
- Label: AI-GENERATED
- AI tool: OpenAI Codex
- Purpose: Publish readable test results for #14.
- Influence: Generated the JUnit summary renderer, workflow integration, tests,
  usage documentation and provenance documentation.
- Validation: 18 tests passed on Python 3.14.3. A separate run verified pass,
  failure, skip and setup-error counts; tests cover missing reports and escaping.
- Revalidation: The current CI branch suite passed all 18 tests on Python 3.14.7.
- PR: #15
- References: [pytest JUnit reports](https://docs.pytest.org/en/stable/how-to/output.html#creating-junitxml-format-files),
  [GitHub job summaries](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-commands#adding-a-job-summary).

## Restaurant details

- Student(s): Zihan Tao GitHub `freesialuo`
- Artifact: `app/routes/restaurants.py`; `app/services/restaurant_service.py`;
  `app/repositories/restaurant_repo.py`; `app/schemas/error.py`;
  `tests/test_restaurant_details.py`; `README.md`; `docs/PROVENANCE.md`
- Label: AI-GENERATED
- AI tool: OpenAI Codex
- Purpose: Implement restaurant details for #16.
- Influence: Generated the layered lookup, missing-resource handling, OpenAPI
  descriptions, isolated tests and documentation.
- Validation: 30 tests passed on Python 3.14.7 after CI integration, covering
  valid and invalid IDs, missing restaurants, storage errors, response fields,
  OpenAPI and test-report summaries. The diff passed whitespace checks.
- PR: #17
- References: [FastAPI errors](https://fastapi.tiangolo.com/tutorial/handling-errors/),
  [path parameters](https://fastapi.tiangolo.com/tutorial/path-params/),
  [additional responses](https://fastapi.tiangolo.com/advanced/additional-responses/).

## JSON write decision evidence (#28)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED; AI tool: OpenAI Codex.
- Artifact: `docs/decisions/json-writes.md`.
- Purpose and influence: complete the existing receipt with implementation and
  isolated test links, responsibility boundaries and deployment trade-offs.
- Validation: 58 transaction/menu tests passed; documentation links and
  `git diff --check` passed. Team explanation remains part of M1 review.
- References: Python lock, temporary-file and replacement documentation linked
  in the decision receipt.


## Customer registration and sign-in (#73)

- Contributor account: `DavidZ666` (issue assignee); implementation assisted by OpenAI Codex.
- Label: AI-GENERATED.
- Artifacts: `app/core/customer_auth.py`, `app/services/customer_service.py`,
  `app/routes/customers.py`, `app/routes/auth.py`, `app/main.py`,
  `tests/test_customer_auth.py`, `docs/API_CONTRACT.md`, `README.md`.
- Purpose and influence: implement registration, salted password hashing,
  credential verification, expiring opaque bearer sessions, route registration,
  credential-error redaction, isolated tests and the downstream guard contract.
- Validation: customer/auth and repository tests: 69 passed; full Python suite:
  481 passed. Tests include fresh-process sign-in, failure-safe storage, role
  injection rejection, invalid credentials, deactivation, token expiry,
  prefix-deployment password redaction and OpenAPI. Representative data files
  were unchanged.
- PR: #104.

## Cart UI review fixes (#96)

- Student: Zihan Tao (GitHub `freesialuo`), reviewing PR #126 by `DavidZ666`.
- Label: AI-GENERATED; AI tool: Claude Code (Claude Opus 5.5).
- Artifacts: `frontend/js/cart.js`, `frontend/js/cart-ui.js`,
  `frontend/js/restaurant-details.js`, `frontend/restaurant.html`,
  `tests/frontend/cart.test.mjs`.
- Purpose and influence: fix review findings on the cart UI. A 404 on a cart
  mutation now reloads the cart. The cart section moves inside `<main>`. Cart
  responses are checked before rendering. Unexpected script errors show a
  generic message. Add-to-cart names now match the visible text, and the add
  buttons reset when the menu reloads. The DOM bindings move from `cart.js`
  into `cart-ui.js`.
- Validation: `node --test "tests/frontend/*.test.mjs"`: 74 passed. Playwright
  E2E: 23 passed. A one-off browser check against a real server ran
  add-to-cart, an out-of-band checkout, the 404 resync and a menu retry. The
  check was not committed. `git diff --check` and `git diff --exit-code data/`
  passed.
- PR: #126.

## M3 runtime images and reverse proxy (#169)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED. Tool: OpenAI Codex.
- Artifacts: `.dockerignore`, `docker/backend/Dockerfile`,
  `docker/frontend/Dockerfile`, `docker/frontend/nginx.conf` and their
  submission copies under `docs/milestone3/`.
- Purpose and influence: package the single-worker backend with writable seed
  data and serve the frontend and API through one public nginx port.
- Validation: both `docker buildx build --platform linux/amd64 --load`
  builds passed. The backend reported healthy and ran as UID 10001. On port
  8080 the proxy served the frontend, API documentation and restaurant data,
  supported registration and sign-in, and preserved the published port in
  redirects from `/app` and `/restaurants/`. All four submission copies
  matched their source files with `cmp`.
- Reference: [issue #169](https://github.com/DavidZ666/Food_delivery/issues/169).

## M3 release archives, Compose and CI smoke test (#170)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED. Tool: OpenAI Codex.
- Artifacts: `docker-compose.yml`, its copy under `docs/milestone3/`,
  `scripts/build_release.sh`, `scripts/smoke_test.sh` and the
  `docker-release` job in `.github/workflows/ci.yml`.
- Purpose and influence: export both amd64 images and use Compose to
  exercise the loaded archives through nginx before CI publishes them.
- Validation: `scripts/build_release.sh` exported both archives. In the
  local Docker rehearsal both services became healthy, the smoke customer
  signed in after restart, and recreating the volume restored the seed catalog.
  The submitted Compose copy served the application on port 9090.
  The integrated checkout passed 1041 pytest tests, 100 Node tests and
  27 Playwright tests. The persisted-account and reset checks each failed
  when exercised against the opposite data state.
- Reference: [issue #170](https://github.com/DavidZ666/Food_delivery/issues/170).

## M3 demonstration data and accounts for every role (#171)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED. Tool: Claude Code (Claude Opus).
- Artifacts: `scripts/seed_demo.py`, the regenerated `data/` files (including
  the new `data/product_ids.json`), `tests/test_seed_demo.py`,
  `tests/browser/data/`, `tests/browser/fixtures.mjs`, the committed-orders
  test in `tests/test_order_repo.py`, `scripts/smoke_test.sh` and the demo
  account table in `README.md`.
- Purpose and influence: generate three restaurants, eight menu items, demo
  accounts for every role (password `bytebites-demo`) and one order in each
  demonstrated status through the application's own services, so evaluators
  of the Docker release can sign in and see reports without running scripts.
  Browser tests now copy their own catalog instead of the demo data, and the
  release smoke test signs in as every demo account and reads the admin
  status-count report.
- Validation: `PYTHONWARNDEFAULTENCODING=1 .venv/bin/python -X utf8 -m pytest
  tests -q --strict-config --strict-markers` reported `1573 passed` (1564
  before). `node --test "tests/frontend/*.test.mjs"` passed 148 tests and the
  Playwright suite passed 27 tests. Against a local server on a copy of the
  new `data/`, all six demo accounts signed in with their roles, a wrong
  password returned 401, and `scripts/smoke_test.sh` printed
  `Release smoke test passed`. A separate Claude Code review agent approved the
  change. `git diff --check` passed. The Docker rehearsal was not run locally
  (Colima was not running).
- Reference: [issue #171](https://github.com/DavidZ666/Food_delivery/issues/171).

## Customer order status and cancellation (#145)

- Student: Yihang Zhao (GitHub `DavidZ666`).
- Label: AI-GENERATED. Tool: OpenAI Codex.
- Artifacts: customer order helpers, shared order view, orders page, checkout
  confirmation, and associated Node/browser tests.
- Purpose: show stored restaurant names, readable status/history and delivery
  progress; add keyboard-accessible confirmed cancellation and stale-order recovery.
- Validation: 1573 pytest tests passed with strict config/markers and UTF-8
  warnings enabled (cache disabled); 163 Node tests and all 30 Chromium browser
  tests passed, including real cancellation/restart and stale-state 409 recovery.
  Stored-name checkout rendering and five delivery labels were verified.
  `git diff --check` and `git diff --exit-code data/` passed; the removed live-name
  helper has no remaining references in frontend or tests.
- PR: #202.

## M3 OpenAPI and API contract alignment check (#162)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED. Tool: Claude Code (Claude Opus).
- Artifacts: `tests/test_api_contract.py`, `docs/API_CONTRACT.md`,
  `app/core/auth.py` and `app/main.py`.
- Purpose and influence: fail the suite when `/openapi.json` and the
  contract's operation tables disagree about operations or status codes, or
  when an operation lacks a summary, description or parameter examples. The
  check found that the cancellation, delivery and report operations had no
  complete status-code rows and that the 13 `/customers/{customer_id}…`
  operations published `customer_id` without a description or example; both
  were fixed without changing runtime behavior.
- Validation: `PYTHONWARNDEFAULTENCODING=1 .venv/bin/python -X utf8 -m pytest
  tests -q --strict-config --strict-markers` reported `1568 passed`;
  `.venv/bin/python -m pytest tests/test_api_contract.py -v` reported
  `65 passed`; `node --test "tests/frontend/*.test.mjs"` reported 148 passed.
  Deleting the report rows, removing 403 from `GET /drivers`, adding a
  nonexistent operation and backticking a method each made the check fail
  with a message naming the operation or line.
- Reference: [issue #162](https://github.com/DavidZ666/Food_delivery/issues/162).

## M3 integration, role-matrix and persistence-failure suite (#165)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED. Tool: Claude Code (Claude Opus).
- Artifacts: `tests/test_m3_integration.py`.
- Purpose and influence: one suite that drives the real API on temporary data.
  It covers the five M3 scenarios: standard fulfillment, an unavailable item,
  a price change, an address change, and cancellation with invalid
  transitions. The fulfillment scenario rereads the reports from a restarted
  process. A role matrix sends each of 28 guarded routes eight kinds of
  caller, and fails if a route is added without a matrix row. Nine order and
  delivery workflows run while `orders.json` cannot be replaced. Each must
  return 500, leave every data file unchanged and then succeed on retry. A
  regression test keeps delivery IDs unique after a cancellation (#149). No
  application code changed and no product defect was found.
- Validation: `PYTHONWARNDEFAULTENCODING=1 .venv/bin/python -X utf8 -m pytest
  tests -q --strict-config --strict-markers`: 1804 passed. The new file alone:
  240 passed. Temporarily letting restaurant owners read reports, or dropping
  the customer ownership check, failed 8 matrix cases each. Keeping temporary
  files after a failed write failed 9 persistence cases.
  `git diff --exit-code data/` and `git diff --check` passed.
- Reference: [issue #165](https://github.com/DavidZ666/Food_delivery/issues/165).

## Dispatch and driver delivery pages (#154)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED. Tool: Claude Code (Claude Opus).
- Artifacts: `frontend/dispatch.html`, `frontend/my-deliveries.html`,
  `frontend/js/deliveries.js`, `frontend/js/delivery-cards.js`,
  `frontend/js/dispatch.js`, `frontend/js/my-deliveries.js`,
  `frontend/js/staff-links.js`, `frontend/css/styles.css`,
  `tests/frontend/deliveries.test.mjs`, `tests/frontend/staff-links.test.mjs`,
  `tests/test_frontend.py` and `tests/test_frontend_design.py`.
- Purpose and influence: give administrators a page to create, assign,
  reassign and cancel deliveries, and give drivers a page to mark their
  deliveries picked up and delivered, with the account page linking each role
  to its page.
- Validation: `pytest tests -q --strict-config --strict-markers` reported
  `1572 passed`. `node --test "tests/frontend/*.test.mjs"` reported
  `# tests 168`, `# pass 168` and `# fail 0`. A manual browser check against
  a scratch data directory covered creating, assigning, reassigning and
  two-step cancelling as an admin, and picking up and delivering as a driver.
  A stale create returned 409 and a delivery reassigned away from the driver
  returned 403. Both errors were announced and the lists reloaded. The
  dispatch page had no horizontal overflow at 320px. A clean-context review
  approved the diff. `git diff --check` and `git diff --exit-code data/`
  passed.
- Reference: [issue #154](https://github.com/DavidZ666/Food_delivery/issues/154).

## Browser fulfillment workflow tests (#166)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED. Tool: Claude Code (Claude Opus).
- Artifacts: `tests/browser/fixtures.mjs` and
  `tests/browser/fulfillment.spec.mjs`.
- Purpose and influence: add test-only admin and driver accounts to the
  browser fixture and drive one order through the real UI with four roles
  (customer checkout, owner order board, admin dispatch and driver assignment,
  driver pickup and delivery, customer status history with the driver name,
  admin revenue report, persistence after a server restart), plus a test that
  customers can cancel placed orders but not orders the restaurant has
  started, and that cancelled orders add no revenue. Locators use roles and
  labels, with one browser context per role.
- Validation: `FOOD_DELIVERY_PYTHON=.venv/bin/python npm run test:e2e`
  reported `30 passed` on two consecutive runs. Temporarily changing the
  expected delivered-order count in the revenue assertion made the
  fulfillment test fail, then it was restored.
  `PYTHONWARNDEFAULTENCODING=1 .venv/bin/python -X utf8 -m pytest tests -q
  --strict-config --strict-markers` reported `1572 passed`.
  `node --test "tests/frontend/*.test.mjs"` reported `# pass 183` and
  `# fail 0`. `git diff --exit-code data/` and `git diff --check` passed.
- Reference: [issue #166](https://github.com/DavidZ666/Food_delivery/issues/166).

## M3 release documentation and release artefacts (#172)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED. Tool: Claude Code (Claude Opus).
- Artifacts: `README.md`, `docs/milestones/M3.md`, `docs/milestone3/README.md`,
  `docs/milestone3/data/*.json` (byte copies of `data/`) and
  `tests/test_release_artifacts.py`.
- Purpose and influence: add the "Run the M3 release with Docker" guide (load
  the two archives, start Compose, demo accounts, walkthroughs of the five
  specification scenarios, reset, roles and known limitations), the M3 evidence
  index with the release procedure, and the `docs/milestone3/` data copies with
  a test that keeps every copy byte-identical to its source. The demo accounts
  table moved to the new section so it exists once.
- Validation: `PYTHONWARNDEFAULTENCODING=1 .venv/bin/python -X utf8 -m pytest
  tests -q --strict-config --strict-markers` reported `1838 passed`.
  `node --test "tests/frontend/*.test.mjs"` reported `# pass 183` and
  `# fail 0`. Every walkthrough step was replayed in order through the API
  with FastAPI's TestClient on a temporary copy of `data/`; the order numbers,
  error messages and report figures matched the README. Page names and button
  labels were checked against `frontend/`. `cmp docker-compose.yml
  docs/milestone3/docker-compose.yml`, `git diff --exit-code data/` and
  `git diff --check` passed. On the complete M3 stack the Playwright suite
  reported `30 passed`. The Docker release rehearsal (Colima, `linux/amd64`:
  `scripts/build_release.sh`, `docker load` of both archives, `docker compose up
  -d --no-build --pull never --wait`, `scripts/smoke_test.sh`) passed on the
  stack at #154; the later stack commits change no file copied into the images.
- Reference: [issue #172](https://github.com/DavidZ666/Food_delivery/issues/172).

## Menu management merge and README walkthrough fixes (#203, #172)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED. Tool: Claude Code (Claude Opus).
- Artifacts: merge of `main` into `menu-frontend` (`frontend/js/staff-links.js`,
  `tests/test_frontend_design.py`, `tests/frontend/staff-links.test.mjs`) and
  `README.md`.
- Purpose and influence: keep both sides of the staff link list and the page
  list when merging Trey's Manage Menu page with the Dispatch and My deliveries
  pages, and update the staff link unit test to the combined list. In the README
  walkthrough, add Manage Menu to the staff tools table, use it for the
  availability and price changes in scenarios 2 and 3 (keeping the `/docs`
  route as an alternative), say that the driver card reads "Picked up" while
  the customer sees Out for delivery, and send the customer back to the
  restaurant page before **Clear cart**.
- Validation: on the merged tree, `node --test "tests/frontend/*.test.mjs"`
  reported `# pass 183` and `# fail 0`. A Playwright script signed in as
  `owner@bytebites.demo` on a copy of the demo data, used Manage Menu to make
  Margherita Pizza unavailable and available again and to set Medium Fries to
  $3.99, and the menu API returned the new values.
- Reference: [PR #203](https://github.com/DavidZ666/Food_delivery/pull/203),
  [issue #172](https://github.com/DavidZ666/Food_delivery/issues/172).

## M3 pre-release review fixes and documentation alignment (#172)

- Student: Zihan Tao (GitHub `freesialuo`).
- Label: AI-GENERATED. Tool: Google Antigravity (Gemini 4 Neon).
- Artifacts: `frontend/js/manage-menu.js`, `tests/test_frontend.py`,
  `README.md`, `docs/API_CONTRACT.md`, `docs/milestones/M3.md`,
  `docs/PROVENANCE.md`, `app/repositories/product_repo.py`,
  `scrum/2026-12-04-m3-overview.md`.
- Purpose and influence: fix review findings on Manage Menu (clear the stuck
  "Loading restaurants..." banner after load, verify the bearer token alongside
  the stored customer, encode path segments, guard against non-finite prices
  and null optional fields, announce save confirmation, and assert the assets
  are served), add Manage Menu to the README page table and M3 evidence index,
  update legacy curl/M1-M2 doc phrasing, add missing EOF newlines, and complete
  the `#145` provenance attribution.
- Validation: `PYTHONWARNDEFAULTENCODING=1 .venv/bin/python -X utf8 -m pytest
  tests -q --strict-config --strict-markers` reported `1856 passed`;
  `node --test "tests/frontend/*.test.mjs"` reported `# pass 183`, `# fail 0`;
  `FOOD_DELIVERY_PYTHON=.venv/bin/python npm run test:e2e` reported `32 passed`;
  `git diff --exit-code data/` and `git diff --check` passed.
- Reference: [issue #172](https://github.com/DavidZ666/Food_delivery/issues/172),
  [PR #203](https://github.com/DavidZ666/Food_delivery/pull/203).
