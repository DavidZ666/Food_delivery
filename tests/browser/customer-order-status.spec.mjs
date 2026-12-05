import { test, expect, signInThroughUi } from "./fixtures.mjs";

const credentials = { email: "order-status@example.com", password: "order-status-password" };

async function setup(page, app, request) {
  const created = await request.post(`${app.url}/customers`, { data: {
    ...credentials, name: "Order Customer", phone: "250-555-0100",
    delivery_address: { address: "1 Main St", city: "Kelowna", province: "BC", postal_code: "V1V 1V1" },
  } });
  expect(created.status()).toBe(201);
  const login = await request.post(`${app.url}/auth/login`, { data: credentials });
  const session = await login.json();
  const headers = { Authorization: `Bearer ${session.access_token}` };
  const management = { Authorization: `Bearer ${await app.signIn()}` };
  const restaurants = await (await request.get(`${app.url}/restaurants`)).json();
  const restaurant = restaurants[0];
  const itemResponse = await request.post(`${app.url}/restaurants/${restaurant.id}/menu`, {
    headers: management, data: { name: "Status test meal", category: "Main", price: 5 },
  });
  expect(itemResponse.status()).toBe(201);
  const item = await itemResponse.json();
  const base = `${app.url}/customers/${session.customer.id}`;
  expect((await request.post(`${base}/cart`, { headers })).ok()).toBeTruthy();
  expect((await request.post(`${base}/cart/items`, {
    headers, data: { product_id: item.product_id, quantity: 1 },
  })).status()).toBe(200);
  const checkout = await request.post(`${base}/checkout`, { headers });
  expect(checkout.status()).toBe(201);
  const order = await checkout.json();
  await signInThroughUi(page, app, credentials);
  return { order, restaurant, management, base };
}

test("stored names, keyboard cancellation and history survive restart", async ({ page, app, request }) => {
  const { order, restaurant, management } = await setup(page, app, request);
  expect((await request.patch(`${app.url}/restaurants/${restaurant.id}`, {
    headers: management, data: { name: "Renamed after checkout" },
  })).status()).toBe(200);
  const nameLookups = [];
  page.on("request", (req) => { if (new URL(req.url()).pathname === "/restaurants") nameLookups.push(req.url()); });
  await page.goto(`${app.url}/app/orders.html`);
  await expect(page.locator("#orders-list")).toContainText(order.restaurant_name);
  await expect(page.locator("#orders-list")).toContainText("Placed");
  await page.getByRole("link", { name: `Order #${order.order_id}`, exact: true }).click();
  await expect(page.locator("#order-detail")).toContainText(order.restaurant_name);
  const cancel = page.getByRole("button", { name: "Cancel order", exact: true });
  await cancel.focus();
  await page.keyboard.press("Enter");
  await page.keyboard.press("Tab");
  await expect(page.getByRole("button", { name: "Keep order" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(cancel).toBeFocused();
  await page.keyboard.press("Enter");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("status")).toHaveText(`Order #${order.order_id} cancelled.`);
  await expect(page.getByRole("list", { name: "Status history" }).getByRole("listitem"))
    .toHaveText([/Placed —/, /Cancelled —/]);
  await expect(cancel).toHaveCount(0);
  await app.restart();
  await signInThroughUi(page, app, credentials);
  await page.goto(`${app.url}/app/orders.html?id=${order.order_id}`);
  await expect(page.getByRole("list", { name: "Status history" })).toContainText("Cancelled");
  await expect(cancel).toHaveCount(0);
  expect(nameLookups).toEqual([]);
});

test("stale cancellation announces 409 and reloads the current state", async ({ page, app, request }) => {
  const { order, management } = await setup(page, app, request);
  await page.goto(`${app.url}/app/orders.html?id=${order.order_id}`);
  await page.getByRole("button", { name: "Cancel order", exact: true }).click();
  expect((await request.post(`${app.url}/orders/${order.order_id}/status`, {
    headers: management, data: { status: "preparing" },
  })).status()).toBe(200);
  await page.getByRole("button", { name: "Confirm cancellation" }).click();
  await expect(page.getByRole("status")).toHaveText("Cannot change order status from preparing to cancelled");
  await expect(page.getByRole("list", { name: "Status history" }).getByRole("listitem"))
    .toHaveText([/Placed —/, /Preparing —/]);
  await expect(page.getByRole("button", { name: "Cancel order", exact: true })).toHaveCount(0);
});

test("delivery labels, driver and legacy name fallback render without live name lookup", async ({ page, app, request }) => {
  const { order } = await setup(page, app, request);
  const states = { pending: "Awaiting driver", assigned: "Driver assigned", picked_up: "Picked up",
    delivered: "Delivered", cancelled: "Delivery cancelled" };
  for (const [status, label] of Object.entries(states)) {
    await page.route("**/customers/*/orders/*", (route) => route.fulfill({ json: {
      ...order, restaurant_name: null, status: "ready_for_pickup",
      status_history: [...order.status_history, { status: "ready_for_pickup", at: order.created_at }],
      delivery: { status, driver_name: "Dana Driver" },
    } }));
    await page.goto(`${app.url}/app/orders.html?id=${order.order_id}`);
    await expect(page.locator("#order-detail")).toContainText(`Restaurant #${order.restaurant_id}`);
    await expect(page.locator("#order-detail")).toContainText(`${label} — Dana Driver`);
    await expect(page.locator("#order-detail")).toContainText("Ready for pickup");
    await expect(page.getByRole("button", { name: "Cancel order", exact: true })).toHaveCount(0);
    await page.unroute("**/customers/*/orders/*");
  }
});
