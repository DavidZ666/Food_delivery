## Team

ByteBites

## Run the M3 release with Docker

You only need Docker to run the Milestone 3 release. Nothing is built or
installed, and nothing is pulled from a registry: the two image archives contain
the application, its dependencies, configuration and demo data.

### Prerequisites

- Docker with the Compose v2 plugin (`docker compose version` prints a v2
  version), for example Docker Desktop on macOS or Windows.
- `backend-m3.tar` and `frontend-m3.tar`, attached to the
  [`m3-release` GitHub release](https://github.com/DavidZ666/Food_delivery/releases/tag/m3-release).
- `docker-compose.yml` from this repository at the `m3-release` tag. The root file
  and `docs/milestone3/docker-compose.yml` are identical.
- Port 8080 free on your machine. To use another port, set `BYTEBITES_PORT`
  before starting: `BYTEBITES_PORT=9090 docker compose up -d` on macOS/Linux,
  `$env:BYTEBITES_PORT=9090; docker compose up -d` in Windows PowerShell, or
  `set BYTEBITES_PORT=9090` and then `docker compose up -d` in Windows `cmd`.
- The images are built for `linux/amd64`. On Apple Silicon, Docker Desktop runs
  them through emulation, so the first start can take a little longer.
- A web browser. Internet access is only needed for cosmetic menu images and
  logos hosted on other sites, and for the Swagger UI scripts that `/docs` loads
  from a CDN. The application itself works offline.

### Start

In the folder that contains `docker-compose.yml` and the two archives, run these
three commands. They are the same in a macOS/Linux terminal and in Windows
PowerShell or `cmd` (Docker Desktop with the WSL 2 backend runs the
`linux/amd64` images directly):

```bash
docker load -i backend-m3.tar
docker load -i frontend-m3.tar
docker compose up -d
```

Each `docker load` prints `Loaded image: bytebites-backend:m3` or
`Loaded image: bytebites-frontend:m3`.

The images are prebuilt, so never add `--build`. The Compose file sets
`pull_policy: never` and has no build section, so it only uses the loaded images.
The frontend starts once the backend health check passes, which takes a few
seconds. `docker compose ps` should list `backend` and `frontend` as running and
healthy. `docker compose up -d --wait` waits for that state before returning.

| Open | URL |
| --- | --- |
| Web application | http://localhost:8080/app/ (http://localhost:8080/ redirects there) |
| Interactive API documentation (Swagger UI) | http://localhost:8080/docs |
| OpenAPI schema | http://localhost:8080/openapi.json |
| Health check | http://localhost:8080/health |

The frontend container serves the pages at `/app/` and forwards every other
path (the API, `/docs` and `/openapi.json`) to the backend container, so the
browser only ever talks to one address.

### Demo accounts (demo only)

> [!WARNING]
> These credentials are **public demonstration values** shipped in `data/` and the
> Docker image. Never reuse them for a real account or deployment.

Every account uses the password `bytebites-demo`.

| Role | Email | Name | Starting state |
| --- | --- | --- | --- |
| `customer` | `customer@bytebites.demo` | Casey Customer | No orders, for the standard fulfilment scenario from scratch |
| `customer` | `customer2@bytebites.demo` | Jordan Repeat | One order in each of `placed`, `preparing`, `ready_for_pickup`, `delivered` and `cancelled` |
| `restaurant_owner` | `owner@bytebites.demo` | Olivia Owner | Manages restaurants, menus and order progression |
| `admin` | `admin@bytebites.demo` | Avery Admin | Dispatches deliveries and reads reports |
| `driver` | `driver@bytebites.demo` | Dana Driver | Delivered the completed demo order |
| `driver` | `driver2@bytebites.demo` | Drew Driver | No deliveries yet |

Seeded catalog (the IDs are needed for the `/docs` steps below):

| Restaurant (ID) | Menu items (product ID, price) |
| --- | --- |
| McDonalds (1) | Big Mac (1, $6.99), Medium Fries (2, $3.49) |
| KFC (2) | Fried Chicken Bucket (3, $12.99), Macaroni Salad (4, $3.49) |
| Lakeside Pizza Co. (3) | Margherita Pizza (5, $14.99), Pepperoni Pizza (6, $16.49), Garlic Knots (7, $5.99), Truffle Mushroom Pizza (8, $21.99, **unavailable**) |

Seeded orders, all placed by Jordan Repeat (`customer2`) for delivery to
22 Vineyard Ave:

| Order | Restaurant | Status | Total |
| --- | --- | --- | --- |
| #1 | McDonalds | Delivered (Delivery #1, Dana Driver) | $17.47 |
| #2 | KFC | Cancelled | $12.99 |
| #3 | Lakeside Pizza Co. | Preparing | $26.97 |
| #4 | KFC | Ready for pickup, no delivery yet | $19.97 |
| #5 | Lakeside Pizza Co. | Placed | $16.49 |

### Finding your way

- Sign in at http://localhost:8080/app/sign-in.html. Signing in opens the
  **Account** page. The header links are Restaurants, Create a restaurant, Edit a
  restaurant, Orders and Account.
- Staff pages are listed under **Staff tools** on the Account page, and only the
  ones your role may open are shown:

  | Role | Staff tools link | Page |
  | --- | --- | --- |
  | `restaurant_owner`, `admin` | Order board | `/app/manage-orders.html` |
  | `restaurant_owner`, `admin` | Manage Menu | `/app/manage-menu.html` |
  | `admin` | Dispatch | `/app/dispatch.html` |
  | `driver` | My deliveries | `/app/my-deliveries.html` |
  | `admin` | Reports | `/app/reports.html` |

- Each browser tab keeps its own sign-in. Open one tab per role (type the
  address into a new tab; a duplicated tab copies the sign-in) and switch between
  them. The scenarios below call them the customer, owner, admin and driver tabs.
- To change a menu item's price or availability, open **Manage Menu** as the
  owner, choose the restaurant, click **Edit** on the item, change **Price** or
  **Available for ordering**, and click **Save changes**. The same change can be
  made through `/docs` as the owner:
  1. Open http://localhost:8080/docs, expand **POST /auth/login**, click
     **Try it out**, enter
     `{"email": "owner@bytebites.demo", "password": "bytebites-demo"}` and click
     **Execute**. Copy the `access_token` value from the response body.
  2. Click **Authorize** at the top of the page, paste the token into the
     `HTTPBearer` value field, click **Authorize**, then **Close**.
  3. Expand **PATCH /restaurants/{restaurant_id}/menu/{product_id}**, click
     **Try it out**, enter the IDs, replace the request body with only the
     fields to change, and click **Execute**. A 200 response returns the updated
     item.

### Demonstration scenarios

Run the scenarios in this order on a fresh volume (`docker compose down -v`, then
`docker compose up -d`). The order and delivery numbers below assume that; each
scenario lists the state it leaves behind.

#### 1. Standard fulfilment: checkout to delivery to reports

1. **Customer tab:** sign in as `customer@bytebites.demo`. Open **Restaurants**,
   select **McDonalds**, click **Add to cart** next to Big Mac, then
   **Check out**. The "Order placed" panel shows Order #6 with status Placed,
   Big Mac at $6.99 and "Deliver to 10 Orchard Way, Kelowna, BC V1V 1V1". The
   cart is empty again.
2. **Owner tab:** sign in as `owner@bytebites.demo` and open **Order board**.
   On Order #6 click **Start preparing**, then **Mark ready for pickup**.
3. **Admin tab:** sign in as `admin@bytebites.demo` and open **Dispatch**.
   Order #6 is listed under **Ready for pickup** (with seeded Order #4). Click
   **Create delivery** on Order #6. "Delivery #2 · Order #6" moves to
   **Active deliveries** with status "Awaiting driver". Choose
   **Dana Driver (250-555-0105)** in the **Driver** list and click **Assign**.
   The status becomes "Driver assigned".
4. **Driver tab:** sign in as `driver@bytebites.demo` and open
   **My deliveries**. Under **Active**, click **Mark picked up** on Delivery #2.
   The card's status becomes "Picked up" (the customer now sees Order #6 as Out
   for delivery). Click **Mark delivered**. The card moves to **Past deliveries**.
5. **Customer tab:** open **Orders**, then **Order #6**. The status is
   Delivered, the history lists every step from Placed to Delivered, and the
   Delivery row reads "Delivered — Dana Driver".
6. **Admin tab:** open **Reports** (Account, Staff tools). Under
   "Revenue by restaurant (delivered orders)", McDonalds now shows 2 delivered
   orders and $24.46 (it was 1 and $17.47). "Orders by status" counts 2
   Delivered.

Rules shown along the way: Dispatch only offers **Create delivery** for orders
that are Ready for pickup, and an order has at most one active delivery (a
second create returns 409 "Order already has an active delivery"). A delivery
cannot be picked up before a driver is assigned, and a driver only sees and
updates their own deliveries. Seeded Order #4 can be dispatched the same way
with `driver2@bytebites.demo`.

#### 2. Unavailable item: checkout is rejected

1. **Customer tab** (`customer@bytebites.demo`): open **Lakeside Pizza Co.**
   The Truffle Mushroom Pizza is listed as Unavailable and its button is
   disabled. Click **Add to cart** next to Margherita Pizza.
2. **Owner tab:** open **Manage Menu**, choose **Lakeside Pizza Co.**, click
   **Edit** on Margherita Pizza, untick **Available for ordering** and click
   **Save changes**. (In `/docs`: PATCH `/restaurants/3/menu/5` with
   `{"is_available": false}`.)
3. **Customer tab:** click **Check out**. The cart shows
   "Checkout failed: Menu item is unavailable. Your cart was not changed." The
   cart still holds the Margherita Pizza, and
   **Orders** shows no new order (Order #6 is still the newest).
4. Clean up: in the owner tab, edit Margherita Pizza again, tick
   **Available for ordering** and click **Save changes**. In the customer tab,
   open **Restaurants**, select **Lakeside Pizza Co.** and click **Clear cart**.
   A cart only holds items from one restaurant, so it must be empty before
   scenario 3.

#### 3. Price change: checkout uses the current price

1. **Customer tab:** open **McDonalds** and click **Add to cart** next to
   Medium Fries. The cart shows $3.49.
2. **Owner tab:** on **Manage Menu**, choose **McDonalds**, click **Edit** on
   Medium Fries, set **Price** to `3.99` and click **Save changes**. (In
   `/docs`: PATCH `/restaurants/1/menu/2` with `{"price": 3.99}`.)
3. **Customer tab:** reload the page. The menu shows Medium Fries at $3.99.
   The cart line still shows $3.49, the price when the item was added, but
   checkout does not trust it. Click **Check out**. Order #7 is saved with Medium Fries at
   $3.99 and a total of $3.99, because checkout recalculates every price from
   the current menu.
4. Earlier orders keep their prices: seeded Order #1 still lists Medium Fries
   at $3.49 (see scenario 4).

#### 4. Address change: new orders use it, old orders keep theirs

1. **Customer tab:** on **Account**, click **Sign out**, then sign in as
   `customer2@bytebites.demo` (Jordan Repeat). Open **Orders**, then **Order #5**:
   "Deliver to 22 Vineyard Ave, Kelowna, BC V1V 1V1".
2. Open **Account**. Under **Delivery address**, change **Address** to
   `99 Lakeshore Rd` and click **Save changes**.
3. Open **Lakeside Pizza Co.**, click **Add to cart** next to Garlic Knots, then
   **Check out**. Order #8 shows "Deliver to 99 Lakeshore Rd, Kelowna, BC
   V1V 1V1".
4. Open **Orders** and select the older orders one by one. Orders #1 to #5
   still show "Deliver to 22 Vineyard Ave", and Order #1 still lists Medium
   Fries at $3.49 with its original $17.47 total, even after scenario 3's price
   change.

#### 5. Cancellation and rejected status changes

1. **Customer tab** (Jordan Repeat): open **Order #5** (Placed). Click
   **Cancel order**, then **Confirm cancellation** (**Keep order** backs out).
   The page announces "Order #5 cancelled." and the history ends with
   Cancelled.
2. Orders #1 (Delivered), #2 (Cancelled) and #3 (Preparing) have no
   **Cancel order** button: customers can only cancel orders that are still
   Placed.
3. A rejected change in the web app: open **Order #8** (Placed) in the customer
   tab. In the **owner tab**, click **Start preparing** on Order #8 in the
   **Order board**. Back in the customer tab, click **Cancel order**, then
   **Confirm cancellation**. The page shows
   "Cannot change order status from preparing to cancelled" and reloads the
   order, which is still Preparing.
4. **Owner tab:** restaurant staff may still cancel a preparing order. On
   Order #8 click **Cancel order**, then **Confirm cancel**. Delivered and
   cancelled orders have no buttons on the board.
5. More rejections in `/docs`, signed in as the owner: POST
   `/orders/2/status` with `{"status": "preparing"}` returns 409
   "Cannot change order status from cancelled to preparing". Signed in as the
   admin, POST `/orders/3/deliveries` returns 409 "Order is not ready for pickup".
   Signed in as the owner, GET `/reports/order-status-counts` returns 403
   "Forbidden", because only administrators read reports.
6. **Admin tab:** reload **Reports**. Cancelled orders appear under
   "Orders by status" and never add revenue.

### Using the API directly

`/docs` lists every endpoint with examples. With curl, sign in first and send
the token as a bearer header. API clients must create the cart with
`POST /customers/{customer_id}/cart` before adding items, otherwise adding
returns 404 "Cart not found" (the web app does this for you). These examples use
POSIX shell syntax (macOS/Linux, Git Bash or WSL); in Windows PowerShell use
`/docs` instead, or call `curl.exe` explicitly:

```bash
curl -X POST http://localhost:8080/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"customer@bytebites.demo","password":"bytebites-demo"}'
# copy "access_token" from the response; customer@bytebites.demo has id 1
TOKEN=paste-the-token-here
curl -X POST http://localhost:8080/customers/1/cart -H "Authorization: Bearer $TOKEN"
curl -X POST http://localhost:8080/customers/1/cart/items -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d '{"product_id": 1, "quantity": 2}'
curl -X POST http://localhost:8080/customers/1/checkout -H "Authorization: Bearer $TOKEN"
```

### Stop and reset

```bash
docker compose stop        # stop; start again with: docker compose up -d
docker compose down        # remove the containers, keep the data volume
docker compose down -v     # also delete the data volume: next start is the seeded demo data again
```

Data lives in the `bytebites-data` volume, so orders and accounts survive
`stop`, `restart` and `down`. Only `down -v` resets them. Every restart signs
everybody out, so sign in again afterwards. To remove the images as well, run
`docker image rm bytebites-backend:m3 bytebites-frontend:m3`.

### Roles

Anyone can browse and search restaurants and menus, and register. Registration
always creates a `customer`. Each role only has the rights listed for it; no role
inherits another's.

| Role | Can do |
| --- | --- |
| `customer` | Manage their own profile, delivery address and account (deactivation); use their own cart (one restaurant at a time) and check out; list and read their own orders; cancel their own orders while still Placed |
| `restaurant_owner` | Create and edit restaurants; add, edit and remove menu items; list and read all orders on the Order board; move orders Placed → Preparing → Ready for pickup; cancel Placed or Preparing orders |
| `admin` | Everything a restaurant owner can do; read or update any customer's profile, deactivate any account and read any customer's orders; create deliveries for ready orders, assign or reassign drivers and cancel deliveries before pickup (Dispatch); mark deliveries picked up or delivered; read the three reports (the only role that can) |
| `driver` | List the deliveries assigned to them (My deliveries); mark them picked up (order becomes Out for delivery) and delivered (order becomes Delivered) |

Staff and admins have no customer cart and cannot cancel through the customer
routes. Missing or expired sign-ins get 401, and wrong roles or another
customer's account get 403. An order ID that belongs to another customer
answers 404, the same as an unknown order. The full
rules are in the [API contract](docs/API_CONTRACT.md#authentication-and-authorization-guards-77).

### Known limitations

- Restaurant owners are not tied to particular restaurants: any
  `restaurant_owner` can edit every restaurant and menu and progress every order.
- The backend runs as a single process (one Uvicorn worker). Locks that keep JSON
  writes consistent live in that process, so it must not be scaled to more
  workers or replicas.
- Sign-in sessions are kept in memory for one hour and are lost whenever the
  backend restarts; accounts and data persist.
- Data is stored in JSON files on the `bytebites-data` volume, not a database.
  Each write replaces one file atomically, and an order and its deliveries live
  in the same file, so they change together. There are no cross-file
  transactions, and power-loss durability is limited
  ([storage decision](docs/decisions/json-writes.md)).
- Some seeded menu images and restaurant logos are external URLs. Without
  internet access they do not load; this is cosmetic and nothing else is
  affected. `/docs` likewise needs internet access for its Swagger UI scripts.
- No payments, refunds, taxes, delivery fees or external delivery services.

## Milestone 3 submission

The [M3 evidence index](docs/milestones/M3.md) maps each M3 requirement to its
code and tests and describes the release procedure. The copies of the Dockerfiles,
Compose file, configuration and demo data that the specification asks for are in
[`docs/milestone3/`](docs/milestone3/README.md).

## Milestone 2 submission

The integrated customer-to-order workflow is implemented. See the
[M2 submission and demo guide](docs/milestones/M2.md) for test results, review
evidence, the 15-minute demonstration and publication checks. Canvas requires the
`m2-integrated-system` **tag URL and its full commit SHA**, not the moving `main`
branch. Publish the tag only after the final documentation PR is reviewed and merged.

## Python Version

Use Python 3.14.7.

## Setup

Clone the repository and enter the project directory:

```bash
git clone https://github.com/DavidZ666/Food_delivery.git
cd Food_delivery
```

Create and activate a virtual environment.

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### Windows PowerShell

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

## Run the Application

From the project root, with the virtual environment activated:

```bash
python -m uvicorn app.main:app --reload
```

The application runs at http://127.0.0.1:8000.

Press Ctrl+C in the terminal to stop the server.

### Account roles

Registration assigns the `customer` role. Restaurant and menu writes require
`restaurant_owner` or `admin`. To assign a role, register an account, stop the
server, and run `python -m scripts.set_role EMAIL ROLE`. The supported roles are
`customer`, `restaurant_owner`, `admin`, and `driver`.

```bash
python -m scripts.set_role ada@example.com driver
```

The role is stored in `data/customers.json` and applies from the next request.

### Demo data

The committed `data/` files hold the demo accounts, catalog and orders listed in
[Demo accounts](#demo-accounts-demo-only) above; the local server uses them too.
The `ready_for_pickup` order has no delivery yet, so dispatch can be shown live,
and the reports show revenue from the delivered order. The files are generated
through the application's services, never edited by hand. To regenerate them
(password hashes and timestamps change, IDs and contents do not), with the
server stopped:

```bash
python -m scripts.seed_demo --force               # rewrites data/
python -m scripts.seed_demo --output /tmp/demo    # or any empty folder
```

Without `--force` the script refuses to replace a non-empty `customers.json` or
`orders.json`. Browser tests use their own catalog in `tests/browser/data/`.
After regenerating `data/`, copy the files to `docs/milestone3/data/` as well;
`tests/test_release_artifacts.py` fails while the copies differ.

## Frontend

The frontend is in `frontend/` and gets served by the same FastAPI server, so
you don't need to run anything extra. Start the server like normal and go to
http://127.0.0.1:8000/app/ (or just http://127.0.0.1:8000/, it redirects).

It's plain HTML and JavaScript. The pages call the API with paths like
`/restaurants`, and since they're on the same server we didn't need any CORS
setup. All the restaurant data comes from the API, nothing is hard-coded.

**Design (#111):** every page shares one header (ByteBites home link, primary
navigation with the current page marked, and a skip link). Colors, type and
spacing are CSS custom properties at the top of `frontend/css/styles.css`, with
a dark scheme that follows the system setting. Text colors meet WCAG AA contrast
in both schemes, keyboard focus is always visible, and reduced-motion settings
are respected. The Bricolage Grotesque typeface is self-hosted in
`frontend/fonts/` under the SIL Open Font License (`OFL.txt`). New views should
reuse the tokens rather than add new colors. `tests/test_frontend_design.py` and
`tests/browser/layout.spec.mjs` check page chrome, contrast, self-hosted assets
and mobile layout from 320px.

| Page | Path | API calls |
|------|------|------|
| Restaurant list | /app/ | `GET /restaurants`, name search and cuisine filtering |
| Create a restaurant | /app/create-restaurant.html | `POST /restaurants` |
| Restaurant details, menu and cart | /app/restaurant.html?id=1 | Restaurant details and menu GET endpoints, cart endpoints, `POST /customers/{customer_id}/checkout` |
| Menu item details | /app/menu-item.html?restaurantId=1&productId=1 | Selected restaurant/item GET endpoint |
| Edit a restaurant | /app/edit-restaurant.html?id={restaurant_id} | `GET /restaurants`, `GET` + `PATCH /restaurants/{restaurant_id}` |
| Create an account | /app/register.html | `POST /customers` |
| Sign in | /app/sign-in.html | `POST /auth/login` |
| Account | /app/account.html | `GET` + `PATCH /customers/{customer_id}`, `POST /customers/{customer_id}/deactivate` |
| Your orders | /app/orders.html (one order: ?id={order_id}) | `GET /customers/{customer_id}/orders[/{order_id}]`, `POST /customers/{customer_id}/orders/{order_id}/cancel` |
| Order board (owner, admin) | /app/manage-orders.html | `GET /orders`, `POST /orders/{order_id}/status`, `POST /orders/{order_id}/cancel` |
| Manage Menu (owner, admin) | /app/manage-menu.html | `GET /restaurants`, `GET` + `POST` + `PATCH` + `DELETE /restaurants/{restaurant_id}/menu[/{product_id}]` |
| Dispatch (admin) | /app/dispatch.html | `GET /orders?status=ready_for_pickup`, `GET /deliveries`, `GET /drivers`, `POST /orders/{order_id}/deliveries`, `PUT /deliveries/{delivery_id}/driver`, `POST /deliveries/{delivery_id}/cancel` |
| My deliveries (driver) | /app/my-deliveries.html | `GET /drivers/me/deliveries`, `POST /deliveries/{delivery_id}/status` |
| Reports (admin) | /app/reports.html | `GET /reports/revenue-by-restaurant`, `GET /reports/top-menu-items`, `GET /reports/order-status-counts` |

**Create form:** checks the required fields first, then sends the request. If
the API sends back a 422 the errors show up next to the fields they belong to.
Server/network errors show at the bottom. When it works it shows the saved
restaurant (with its new ID) and a link to edit it.

**Edit form:** pick a restaurant from the dropdown (or open it with `?id=`)
and it loads into the form. Only the fields you changed get sent in the PATCH.
If you clear an optional field (description, logo URL, or a day's hours) it
sends `null` so it gets removed. Required fields can't be blank, and if you
didn't change anything it just says so and doesn't send anything. Unknown IDs
and errors are shown without wiping what you typed.

**Accounts (#95):** register, then sign in. The session token is kept in
`sessionStorage` (it ends when the tab closes or the server restarts) and is
sent as a bearer token on every request, including the restaurant forms. The
account page loads the profile from the API, sends only the changed fields,
and can sign out or deactivate the account after a confirmation. A 401 clears
the stored session and asks you to sign in again; a 403 says the account is not
allowed to do that.

**Checkout and orders (#97):** the cart on the restaurant page has a Check out
button (disabled while the cart is empty). It calls the checkout endpoint, which
rechecks the menu and saves the order at current prices. The saved order then
shows above the cart with its items, delivery address and the total the backend
saved, and the cart reloads empty. If checkout is rejected (for example an item
became unavailable) the error is shown and the cart stays as it was, since the
backend didn't change anything. If the order is saved but the cart can't be
reloaded afterwards, the message still gives the order number and the cart
controls stay disabled until Reload cart works. The Orders page in the nav lists the signed-in
customer's orders newest first and `orders.html?id=N` shows one order. Unknown
order IDs show "Order not found". Orders and checkout confirmations use the
restaurant name saved at checkout (legacy orders show `Restaurant #id`), readable
status labels, status history, and delivery progress when available. Customers
can cancel placed orders from the detail view with a confirmation step. A stale
cancellation reports the backend error and reloads the current order.

The JS is split up so most of it can be tested:
- `js/api.js` makes the requests and turns errors into an `ApiError`
- `js/restaurant-form.js` has the validation and builds the request bodies (no DOM code, so the node tests can use it)
- `js/form-ui.js` shows status messages and field errors
- `js/session.js` stores the signed-in session
- `js/account-form.js` has the account validation and request bodies (no DOM code)
- `js/cart.js` has the cart and checkout requests and state (no DOM code), `js/cart-ui.js` draws the cart panel
- `js/orders.js` checks and loads orders (no DOM code), `js/order-view.js` draws one order for both the
  checkout confirmation and the orders page, `js/orders-page.js` runs the orders page

## API Endpoints

See [the API contract](docs/API_CONTRACT.md) for field rules, request/response
examples, PATCH differences, errors, ID allocation and storage limits across all
M1–M3 endpoints (restaurants, menus, customers, auth, carts, checkout, orders,
deliveries and reports). `/docs` provides executable examples; `/openapi.json`
provides their machine-readable schemas.

The contract examples are exercised with isolated data:

```bash
python -m pytest tests/test_api_contract.py -v
```

Core restaurant and menu endpoints (see [the API contract](docs/API_CONTRACT.md)
and `/docs` for the full list including customer, cart, checkout, order
lifecycle, delivery and reporting routes):


| Method | Path | Description |
|--------|------|-------------|
| GET | /health | Returns HTTP 200 and `{"status": "ok"}` |
| GET | /restaurants | Lists restaurants; optional `name` substring and `cuisine` exact-match filters |
| POST | /restaurants | Creates a restaurant; returns HTTP 201 |
| GET | /restaurants/{restaurant_id}/menu | Returns the restaurant menu |
| POST | /restaurants/{restaurant_id}/menu | Creates a menu item |
| PATCH | /restaurants/{restaurant_id}/menu/{product_id} | Updates a menu item |
| DELETE | /restaurants/{restaurant_id}/menu/{product_id} | Removes a menu item |
| GET | /restaurants/{restaurant_id}/menu/{product_id} | Returns a menu item belonging to the restaurant |
| GET | /restaurants/{restaurant_id} | Returns details for a stored restaurant ID |
| PATCH | /restaurants/{restaurant_id} | Partially updates a restaurant and returns its complete representation |
| GET | /docs | Opens the interactive API documentation |

Open these URLs while the server is running:

- http://127.0.0.1:8000/health
- http://127.0.0.1:8000/restaurants
- http://127.0.0.1:8000/docs

### Create a restaurant

Send `POST /restaurants` with a `restaurant_owner` or `admin` bearer token (see
[Using the API directly](#using-the-api-directly)) and the required `name`,
`cuisine` and `location` (address, city, province, postal_code). Required text
is trimmed and must be nonblank. Optional `description`, `logo_url` and `hours`
use the existing restaurant response fields. Hours contain optional weekday
strings.

```bash
curl -X POST http://127.0.0.1:8000/restaurants \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"name":"New Café","cuisine":"Fusion","location":{"address":"3 Main St","city":"Kelowna","province":"BC","postal_code":"V1V 1V3"}}'
```

Success returns HTTP 201 with the persisted restaurant and its generated `id`.
IDs start at 1 for empty storage and otherwise use the largest stored ID plus
one. Existing records and menu relationships are preserved. The new record
appears in `GET /restaurants`, including after an application restart.

Missing or invalid fields, unknown fields (including nested fields), and
client-supplied IDs return HTTP 422 without changing storage. Missing files,
invalid stored records or IDs, and write failures return HTTP 500; storage is
not silently initialized. See `/docs` for request and response schemas.

### Search and read restaurants

Search by a literal substring of the restaurant name:

```bash
curl --get --data-urlencode "name=Mc" http://127.0.0.1:8000/restaurants
```

Search matches restaurant names only, ignoring case and surrounding query
whitespace. Punctuation is literal. Omitted or blank queries return the full
list; no matches return HTTP 200 with `[]`.

Use an integer `id` from the restaurant list to retrieve its details:

```bash
curl http://127.0.0.1:8000/restaurants/1
```

The endpoint returns the same fields as the restaurant list. Unknown IDs
return HTTP 404; non-integer IDs return HTTP 422.

### Filter restaurants by cuisine

Use the optional `cuisine` query parameter to filter restaurants:

```bash
curl --get \
  --data-urlencode "cuisine=Fast Food" \
  http://127.0.0.1:8000/restaurants
```

Cuisine filtering uses a case-insensitive exact match. Surrounding
query whitespace is ignored. An omitted or blank cuisine parameter
does not restrict the results.

Name search and cuisine filtering can be combined:

```bash
curl --get \
  --data-urlencode "name=mc" \
  --data-urlencode "cuisine=Fast Food" \
  http://127.0.0.1:8000/restaurants
```

When both parameters are supplied, a restaurant must match both.
Name search remains a case-insensitive literal substring match.
Results retain storage order and the existing restaurant fields.

No matches or an empty restaurant collection return HTTP 200 with `[]`.
Reads do not modify stored data. Missing or malformed storage remains
a server error rather than an empty search result.

## Data and Configuration

The restaurant-list endpoint reads `data/restaurants.json`.
This file contains three demo restaurants ([demo accounts](#demo-accounts-demo-only)). Each restaurant has a required `id (int)`, `name`, `cuisine`, and `location` (address, city, province, postal code). Each restaurant also has optional fields `description`, `logo_url`, and weekly `hours`. The model is defined in `app/schemas/restaurant.py`.

The default data directory is the repository's `data` directory.
Set the `FOOD_DELIVERY_DATA_DIR` environment variable to use a
different directory. That directory must contain `restaurants.json`.
Menu requests also require `products.json` in the same directory.
Customer accounts are stored in `customers.json`, carts in `carts.json` and
the highest product ID ever issued in `product_ids.json`; the committed files hold
the seeded demo data.
Orders are stored in `orders.json` as append-only snapshots;
see [the order contract](docs/API_CONTRACT.md#m2-order-contract-89). Customers check
out their cart with `POST /customers/{customer_id}/checkout`, which saves the
order at current menu prices and consumes the cart in the same atomic order
write; cart edits wait for an in-progress checkout. Failed order writes leave
cart bytes unchanged ([checkout](docs/API_CONTRACT.md#checkout-90)). Cart reads
apply internal consumption receipts; raw cart files can retain purchased items
until the next successful mutation. Use the cart repository and back up/restore
`carts.json` and `orders.json` together.
They can list their orders or read one with `GET /customers/{customer_id}/orders[/{order_id}]`;
administrators can read any customer's orders ([order retrieval](docs/API_CONTRACT.md#order-retrieval-92)).

Customer registration (`POST /customers`) and sign-in (`POST /auth/login`) are
available. Registration stores a salted password hash and returns an active
customer account; sign-in returns an opaque bearer token valid for one hour.
Sessions are in memory and end on server restart; accounts persist and can sign
in again. Reusable authentication, role and customer-ownership guards are available
in `app/core/auth.py`; see [the guard contract](docs/API_CONTRACT.md#authentication-and-authorization-guards-77).
Restaurant and menu writes require a restaurant owner or admin token; browsing
stays public ([write authorization](docs/API_CONTRACT.md#restaurant-and-menu-write-authorization-78)).
Signed-in customers can read and update their profile and delivery address or
deactivate their account ([profile contract](docs/API_CONTRACT.md#profile-and-deactivation-75)).
Customers can create and retrieve their single active cart with backend-calculated
totals ([cart endpoints](docs/API_CONTRACT.md#active-cart-endpoints-82)) and add
available menu items from one restaurant ([add to cart](docs/API_CONTRACT.md#add-to-cart-84)),
then change quantities, remove items or clear the cart
([update, remove and clear](docs/API_CONTRACT.md#update-remove-and-clear-86)).
See [the customer/auth API contract](docs/API_CONTRACT.md#registration-and-sign-in-73)
for request examples, error codes and the credential contract.

The restaurant request follows this path:

Route → Service → Repository → JSON file

Restaurant and menu writes serialize the complete read/modify/write
operation within one process, and reads wait for any write in progress so
replacement also works on Windows (#117). They sync a temporary file in the data directory
before atomically replacing the target; failures before replacement preserve
the original file and clean up temporary files.
Run **one application worker** against a local data directory. Multiple
processes or external writers sharing that directory are unsupported.
Atomic replacement prevents partial JSON; power-loss durability of the
directory entry is not guaranteed. See [the write decision](docs/decisions/json-writes.md).

The route handles HTTP requests and declares the Pydantic response
model. The service delegates to the repository, which reads the
configured JSON file.

## Run Tests

From the project root, with dependencies installed and the virtual
environment activated:

```bash
python -m pytest -v
```

Starting the server separately is not required.

The frontend tests need Node.js 22+ (no npm install needed):

```bash
node --test "tests/frontend/*.test.mjs"
```

Tests cover:

- The health endpoint.
- The restaurant-list endpoint, including optional field support.
- Restaurant details and invalid or unknown IDs.
- Restaurant repository data loading.
- Name search and empty results.
- Menu browsing, item ownership and missing resources.
- Failure cases: missing data file, invalid JSON, and missing required fields.
- Restaurant creation, request validation, restart persistence, concurrent
  creation, invalid stored IDs, and failed writes that preserve original data.
- The whole customer to order workflow through the API, including a price
  change before checkout and a restart, and a check that add to cart and checkout
  reject the same menu items (`tests/test_m2_integration.py`).
- Milestone 3 end-to-end fulfillment, order lifecycle and cancellation,
  historical snapshot integrity, delivery dispatch and completion, read-only
  reports, the full role authorization matrix, persistence-failure recovery,
  OpenAPI contract alignment, demo-data seeding, and `docs/milestone3/` release
  artifact parity (`tests/test_m3_integration.py`, `tests/test_order_lifecycle.py`,
  `tests/test_order_cancellation.py`, `tests/test_order_history_integrity.py`,
  `tests/test_delivery_dispatch.py`, `tests/test_delivery_progress.py`,
  `tests/test_reports_api.py`, `tests/test_seed_demo.py`,
  `tests/test_release_artifacts.py`, and `tests/browser/fulfillment.spec.mjs`).
- The shared menu item lookup used by the cart and checkout (`tests/test_catalog.py`).
- The frontend pages get served, and the form fields match the API's
  `RestaurantCreate`/`RestaurantUpdate` models (`tests/test_frontend.py`).
- The frontend JS: request bodies, validation, and 422/404/500/network errors
  (`tests/frontend/`). The JSON files in `tests/frontend/` are used by both the
  node tests and pytest, so if the form and the API stop matching a test fails.

Tests use temporary files created with pytest's `tmp_path`.
Backend tests use `monkeypatch` to temporarily set
`FOOD_DELIVERY_DATA_DIR`. Tests do not modify committed data.

Test file and subprocess text I/O must pass `encoding="utf-8"`, matching
storage, so results do not depend on the platform locale (#69). CI sets
`PYTHONWARNDEFAULTENCODING=1` and pytest turns the resulting `EncodingWarning`
into an error; run the same check locally with
`PYTHONWARNDEFAULTENCODING=1 python -m pytest`.

## Continuous Integration

Pull requests and pushes to `main` automatically install the project
dependencies and run the complete pytest suite (and the node frontend tests)
using GitHub Actions.

In **Actions**, select a CI run to view test counts and failing test names.
Download the JUnit report from **Artifacts** as `pytest-results-python-3.14`
(retained for 7 days). Available results are published even when tests fail;
unavailable results are reported explicitly.

## Repository Structure

```text
app/
├── main.py           # FastAPI application and router registration
├── routes/           # HTTP endpoints
├── services/         # Application logic
├── repositories/     # JSON data access
├── schemas/          # Pydantic response models
└── core/             # Data-directory configuration
frontend/             # HTML, CSS and JavaScript served at /app/
data/                 # Representative JSON data
tests/                # Automated tests (tests/frontend/ for JavaScript)
requirements.txt      # Python dependencies
README.md             # Setup, usage, and collaboration instructions
```

## Restaurant Menus

`GET /restaurants/1/menu` returns the restaurant's items in stored order,
including unavailable items. `GET /restaurants/1/menu/1` returns one item.
Existing restaurants with no items return `[]`. Unknown restaurants, unknown
items and items belonging to another restaurant return HTTP 404; non-integer
IDs return HTTP 422. See `/docs` for response fields.

### Create a menu item (#46)

Requires a `restaurant_owner` or `admin` bearer token:

```bash
curl -X POST http://127.0.0.1:8000/restaurants/1/menu \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"name":"Soup","category":"Main","price":5.5}'
```

Use an existing restaurant ID. Success returns the complete item (201), with
the next product ID across all restaurants; deleted IDs are never reissued
(the high-water mark is kept in `product_ids.json`). Keep this file with backups.
When absent, migration seeds it from live products and existing cart/order
references; IDs erased before migration and absent everywhere cannot be recovered.
Malformed references reject migration. Concurrent creation requests in
one process preserve all records and allocate unique IDs. Existing item fields
and positive, unique integer product IDs are validated before writing; invalid
storage returns 500 without replacement. Request fields retain the
[API contract](docs/API_CONTRACT.md), including ignored client-supplied IDs.

Run `python -m pytest tests/test_menu_creation.py -v` for isolated creation,
concurrency, validation and write-failure checks.
Run `python -m pytest tests/test_menu_creation_persistence.py -v` to verify new
items, ownership, defaults and subsequent ID allocation in a fresh process (#47).

## M1 browser acceptance (#29, #33, #41, #42)

The home page loads actual restaurants and cuisine choices from the API. Search
by name, select a cuisine, and click Search. Select a restaurant for its details
and menu, then select a menu item. Each page reports loading, empty and failure
states. Unavailable items remain visible. Restaurant details link to the existing
edit form; menu errors can be retried without losing restaurant details.
Submitted filters stay in the URL and are restored on reload and browser back.

Browser tests require Node.js 22+ and an installed Python environment:

```bash
npm ci
npx playwright install chromium
npm run test:e2e
```

The browser runner starts its own server using `.venv/bin/python`; set
`FOOD_DELIVERY_PYTHON` to another interpreter if needed. Each test uses temporary
data copies and checks the representative files remain unchanged. It also tests
creation/editing and persistence across an actual server restart.

Menu updates omit fields to preserve them. Explicit nulls and nonfinite prices
are rejected with 422 before writing, as these values cannot be represented by
the menu response schema. Empty updates remain no-ops; supplied IDs and unknown
fields remain ignored to preserve the existing API contract.

### Menu update persistence (#49)

Requires a `restaurant_owner` or `admin` bearer token:

```bash
curl -X PATCH http://127.0.0.1:8000/restaurants/1/menu/1 \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"price":6.5,"is_available":false}'
```

Use IDs returned by the API. A successful update returns the complete item
(200); menu and item reads retain the updated values, IDs and restaurant
ownership after restart. Unknown restaurants, items or wrong-owner items return
404. Invalid inputs return 422. Rejected requests and failures before file
replacement preserve both stored collections; storage failures return 500.
See [the API contract](docs/API_CONTRACT.md) for field rules and storage limits.

Run the focused acceptance checks with:

```bash
python -m pytest tests/test_menu_update_persistence.py tests/test_api_contract.py -v
```

The tests use temporary data, read back updates in a fresh Python process and
inject temporary-file, serialization and replacement failures. They also check
partial updates, no-ops, unchanged ownership and retry after a failed write.
All menu writes share the same transaction, preserving omitted fields and
concurrent changes within one process. Deletion preserves every other record.
