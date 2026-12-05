// Full fulfillment workflow through the real UI with four roles (#166).
// Each staff role gets its own browser context because sessions live in
// sessionStorage. Only the menu is seeded through the API.
import {
  test,
  expect,
  signInThroughUi,
  ADMIN_CREDENTIALS,
  DRIVER_CREDENTIALS,
  DRIVER_NAME,
  MANAGER_CREDENTIALS,
} from "./fixtures.mjs";

const CUSTOMER = { email: "fulfillment@example.com", password: "fulfillment-password" };

const REGISTRATION = [
  ["Name", "Fulfillment Customer"],
  ["Phone", "250-555-0166"],
  ["Email", CUSTOMER.email],
  ["Password", CUSTOMER.password],
  ["Address", "166 Delivery Lane"],
  ["City", "Kelowna"],
  ["Province", "BC"],
  ["Postal code", "V1V 1V1"],
];

const money = (amount) => `$${amount.toFixed(2)}`;

async function seedMenu(app, request) {
  const headers = { Authorization: `Bearer ${await app.signIn()}` };
  const created = await request.post(`${app.url}/restaurants`, {
    headers,
    data: {
      name: "Fulfillment Kitchen",
      cuisine: "Test",
      location: { address: "1 Test Street", city: "Kelowna", province: "BC", postal_code: "V1V 1V1" },
    },
  });
  expect(created.status()).toBe(201);
  const restaurant = await created.json();

  const item = await request.post(`${app.url}/restaurants/${restaurant.id}/menu`, {
    headers,
    data: { name: "Fulfillment Noodles", category: "Main", price: 11.5, is_available: true },
  });
  expect(item.status()).toBe(201);
  return { restaurant, noodles: await item.json() };
}

// Listen before acting so a fast response is not missed.
async function responseFor(page, method, pathname, action) {
  const pending = page.waitForResponse((response) =>
    response.request().method() === method && pathname.test(new URL(response.url()).pathname));
  await action();
  return pending;
}

async function registerAndSignIn(page, app) {
  await page.goto(`${app.url}/app/register.html`);
  for (const [label, value] of REGISTRATION) {
    await page.getByRole("textbox", { name: label, exact: true }).fill(value);
  }
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/sign-in\.html\?registered=1$/);
  await signInThroughUi(page, app, CUSTOMER);
}

// Adds one item to an empty cart and checks out through the restaurant page.
async function placeOrder(page, app, seed, quantity = 1) {
  await page.goto(`${app.url}/app/restaurant.html?id=${seed.restaurant.id}`);
  for (let i = 0; i < quantity; i++) {
    const added = await responseFor(page, "POST", /\/cart\/items$/,
      () => page.getByRole("button", { name: `Add to cart: ${seed.noodles.name}`, exact: true }).click());
    expect(added.status()).toBe(200);
  }
  const checkout = await responseFor(page, "POST", /\/customers\/\d+\/checkout$/,
    () => page.getByRole("button", { name: "Check out", exact: true }).click());
  expect(checkout.status()).toBe(201);
  const order = await checkout.json();
  await expect(page.getByRole("link", { name: "View this order" })).toBeVisible();
  return order;
}

// One browser context per staff role; opens the staff page from the account page.
async function openStaffPage(browser, app, credentials, linkName) {
  const context = await browser.newContext();
  const page = await context.newPage();
  await signInThroughUi(page, app, credentials);
  await page.getByRole("region", { name: "Staff tools" }).getByRole("link", { name: linkName, exact: true }).click();
  await expect(page.getByRole("heading", { level: 1, name: linkName })).toBeVisible();
  return page;
}

function card(scope, heading) {
  return scope.getByRole("listitem").filter({
    has: scope.page().getByRole("heading", { name: heading, exact: true }),
  });
}

function revenueCells(page, restaurantName) {
  const table = page.getByRole("table", { name: "Revenue by restaurant (delivered orders)" });
  return table.getByRole("row").filter({
    has: page.getByRole("rowheader", { name: restaurantName, exact: true }),
  }).getByRole("cell");
}

function statusCount(page, label) {
  const table = page.getByRole("table", { name: "Orders by status" });
  return table.getByRole("row").filter({
    has: page.getByRole("rowheader", { name: label, exact: true }),
  }).getByRole("cell");
}

async function expectDeliveredOrder(page, app, order, restaurantName) {
  await page.goto(`${app.url}/app/orders.html`);
  const row = page.getByRole("listitem").filter({
    has: page.getByRole("link", { name: `Order #${order.order_id}`, exact: true }),
  });
  await expect(row).toContainText(restaurantName);
  await expect(row).toContainText(/(^|· )Delivered( ·|$)/);
  await row.getByRole("link", { name: `Order #${order.order_id}`, exact: true }).click();

  const main = page.getByRole("main");
  await expect(main.getByText("Delivered", { exact: true })).toBeVisible();
  await expect(main.getByText(`Delivered — ${DRIVER_NAME}`, { exact: true })).toBeVisible();
  await expect(main.getByRole("listitem")).toHaveText([
    /^Placed — /,
    /^Preparing — /,
    /^Ready for pickup — /,
    /^Out for delivery — /,
    /^Delivered — /,
  ]);
  await expect(main.getByRole("row", { name: /^Total/ })).toContainText(money(order.total));
  await expect(main.getByRole("button", { name: "Cancel order" })).toHaveCount(0);
}

test("an order moves from checkout to delivered across four roles and survives a restart", async ({
  page,
  app,
  request,
  browser,
}) => {
  const seed = await seedMenu(app, request);
  const restaurantName = seed.restaurant.name;
  const contexts = [];
  const staff = async (credentials, link) => {
    const staffPage = await openStaffPage(browser, app, credentials, link);
    contexts.push(staffPage.context());
    return staffPage;
  };

  try {
    // 1. Customer registers, fills the cart and checks out.
    await registerAndSignIn(page, app);
    const order = await placeOrder(page, app, seed, 2);
    expect(order.status).toBe("placed");
    expect(order.total).toBe(23);
    const orderLabel = `Order #${order.order_id}`;

    // 2. Restaurant owner prepares the order on the order board.
    const owner = await staff(MANAGER_CREDENTIALS, "Order board");
    const boardCard = card(owner.getByRole("region", { name: "Orders" }), orderLabel);
    await expect(boardCard).toContainText("Status: Placed");
    await boardCard.getByRole("button", { name: "Start preparing", exact: true }).click();
    await expect(owner.getByRole("status")).toHaveText(`${orderLabel} is now Preparing.`);
    await expect(boardCard).toContainText("Status: Preparing");
    await boardCard.getByRole("button", { name: "Mark ready for pickup", exact: true }).click();
    await expect(owner.getByRole("status")).toHaveText(`${orderLabel} is now Ready for pickup.`);
    await expect(boardCard).toContainText("Status: Ready for pickup");
    await expect(boardCard.getByRole("button", { name: "Cancel order" })).toHaveCount(0);

    // 3. Admin creates a delivery and assigns the driver.
    const admin = await staff(ADMIN_CREDENTIALS, "Dispatch");
    const ready = admin.getByRole("region", { name: "Ready for pickup" });
    const created = await responseFor(admin, "POST", /\/orders\/\d+\/deliveries$/,
      () => card(ready, orderLabel).getByRole("button", { name: "Create delivery", exact: true }).click());
    expect(created.status()).toBe(201);
    const delivery = await created.json();
    const deliveryLabel = `Delivery #${delivery.delivery_id}`;
    await expect(admin.getByRole("status")).toHaveText(`${deliveryLabel} created for ${orderLabel}.`);
    await expect(card(ready, orderLabel)).toHaveCount(0);

    const active = card(admin.getByRole("region", { name: "Active deliveries" }), `${deliveryLabel} · ${orderLabel}`);
    await expect(active).toContainText("Status: Awaiting driver");
    await active.getByLabel("Driver").selectOption({ label: `${DRIVER_NAME} (250-555-0102)` });
    await active.getByRole("button", { name: "Assign", exact: true }).click();
    await expect(admin.getByRole("status")).toHaveText(`${deliveryLabel} assigned to ${DRIVER_NAME}.`);
    await expect(active).toContainText("Status: Driver assigned");
    await expect(active).toContainText(`Driver: ${DRIVER_NAME}`);

    // 4. Driver picks the order up and delivers it.
    const driver = await staff(DRIVER_CREDENTIALS, "My deliveries");
    const current = card(driver.getByRole("region", { name: "Active" }), `${deliveryLabel} · ${orderLabel}`);
    await current.getByRole("button", { name: "Mark picked up", exact: true }).click();
    await expect(driver.getByRole("status")).toHaveText(`${deliveryLabel} is now picked up.`);
    await expect(current).toContainText("Status: Picked up");
    await current.getByRole("button", { name: "Mark delivered", exact: true }).click();
    await expect(driver.getByRole("status")).toHaveText(`${deliveryLabel} is now delivered.`);
    await expect(current).toHaveCount(0);
    const past = card(driver.getByRole("region", { name: "Past deliveries" }), `${deliveryLabel} · ${orderLabel}`);
    await expect(past).toContainText("Status: Delivered");
    await expect(past.getByRole("button")).toHaveCount(0);

    // 5. Customer sees the delivered order with its history and driver.
    await expectDeliveredOrder(page, app, order, restaurantName);

    // 6. Admin reports count the delivered order as revenue.
    await admin.goto(`${app.url}/app/account.html`);
    await admin.getByRole("link", { name: "Reports", exact: true }).click();
    await expect(revenueCells(admin, restaurantName)).toHaveText(["1", money(order.total)]);
    await expect(statusCount(admin, "Delivered")).toHaveText(["1"]);

    // 7. Everything is still there after a restart (sessions are not).
    await app.restart();
    await signInThroughUi(page, app, CUSTOMER);
    await expectDeliveredOrder(page, app, order, restaurantName);

    await signInThroughUi(admin, app, ADMIN_CREDENTIALS);
    await admin.goto(`${app.url}/app/reports.html`);
    await expect(revenueCells(admin, restaurantName)).toHaveText(["1", money(order.total)]);

    await signInThroughUi(driver, app, DRIVER_CREDENTIALS);
    await driver.goto(`${app.url}/app/my-deliveries.html`);
    await expect(card(driver.getByRole("region", { name: "Past deliveries" }), `${deliveryLabel} · ${orderLabel}`))
      .toContainText(`Driver: ${DRIVER_NAME}`);
    await expect(driver.getByText("No deliveries are assigned to you right now.")).toBeVisible();
  } finally {
    await Promise.all(contexts.map((context) => context.close()));
  }
});

test("customers cancel placed orders but not ones the restaurant has started", async ({
  page,
  app,
  request,
  browser,
}) => {
  const seed = await seedMenu(app, request);
  let ownerContext;
  let adminContext;

  try {
    await registerAndSignIn(page, app);
    const first = await placeOrder(page, app, seed);
    const second = await placeOrder(page, app, seed);

    // The customer cancels the first order while it is still placed.
    await page.goto(`${app.url}/app/orders.html?id=${first.order_id}`);
    await page.getByRole("button", { name: "Cancel order", exact: true }).click();
    const cancelled = await responseFor(page, "POST", /\/orders\/\d+\/cancel$/,
      () => page.getByRole("button", { name: "Confirm cancellation", exact: true }).click());
    expect(cancelled.status()).toBe(200);
    await expect(page.getByRole("status")).toHaveText(`Order #${first.order_id} cancelled.`);
    await expect(page.getByRole("main").getByText("Cancelled", { exact: true })).toBeVisible();

    // The owner sees it cancelled with no actions, and starts the second one.
    const owner = await openStaffPage(browser, app, MANAGER_CREDENTIALS, "Order board");
    ownerContext = owner.context();
    const orders = owner.getByRole("region", { name: "Orders" });
    const firstCard = card(orders, `Order #${first.order_id}`);
    await expect(firstCard).toContainText("Status: Cancelled");
    await expect(firstCard.getByRole("button")).toHaveCount(0);

    const secondCard = card(orders, `Order #${second.order_id}`);
    await secondCard.getByRole("button", { name: "Start preparing", exact: true }).click();
    await expect(owner.getByRole("status")).toHaveText(`Order #${second.order_id} is now Preparing.`);

    // The customer can no longer cancel the order being prepared.
    await page.goto(`${app.url}/app/orders.html?id=${second.order_id}`);
    const detail = page.getByRole("main");
    await expect(detail.getByText("Preparing", { exact: true })).toBeVisible();
    await expect(detail.getByRole("listitem")).toHaveText([/^Placed — /, /^Preparing — /]);
    await expect(detail.getByRole("button", { name: "Cancel order" })).toHaveCount(0);

    // Cancelled orders never count as revenue.
    const admin = await openStaffPage(browser, app, ADMIN_CREDENTIALS, "Reports");
    adminContext = admin.context();
    await expect(admin.getByRole("table", { name: "Revenue by restaurant (delivered orders)" }))
      .toContainText("No delivered orders yet.");
    await expect(statusCount(admin, "Cancelled")).toHaveText(["1"]);
    await expect(statusCount(admin, "Preparing")).toHaveText(["1"]);
  } finally {
    await ownerContext?.close();
    await adminContext?.close();
  }
});
