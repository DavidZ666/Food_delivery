import test from "node:test";
import assert from "node:assert/strict";
import { ApiError } from "../../frontend/js/api.js";
import {
  DELIVERY_LABELS,
  INVALID_ORDER,
  canCustomerCancel,
  cancelOrder,
  deliveryText,
  fetchOrder,
  fetchOrders,
  historyEntries,
  isOrder,
  money,
  orderIdFrom,
  placedAt,
  restaurantText,
} from "../../frontend/js/orders.js";
import { ORDER_STATUSES } from "../../frontend/js/order-status.js";

const order = {
  order_id: 3,
  customer_id: 7,
  restaurant_id: 101,
  delivery_address: { address: "1 Main St", city: "Kelowna", province: "BC", postal_code: "V1V 1V1" },
  items: [
    { product_id: 1, name: "Taco", unit_price: 5, quantity: 3, line_total: 15 },
    { product_id: 2, name: "Churro", unit_price: 2, quantity: 1, line_total: 2 },
  ],
  subtotal: 17,
  total: 17,
  status: "placed",
  created_at: "2026-11-20T23:32:36.123456Z",
  status_history: [{ status: "placed", at: "2026-11-20T23:32:36.123456Z" }],
};

test("isOrder accepts a backend order", () => {
  assert.equal(isOrder(order), true);
});

test("isOrder accepts an M3 order with snapshot, history and delivery fields", () => {
  const m3 = {
    ...order,
    status: "out_for_delivery",
    restaurant_name: "Testaurant",
    status_history: [
      { status: "placed", at: "2026-11-20T23:32:36.123456Z" },
      { status: "preparing", at: "2026-11-20T23:40:00Z" },
      { status: "ready_for_pickup", at: "2026-11-20T23:50:00Z" },
      { status: "out_for_delivery", at: "2026-11-21T00:05:00Z" },
    ],
    delivery: { delivery_id: 1, status: "picked_up", driver_name: "Dana Driver" },
  };
  assert.equal(isOrder(m3), true);
  // orders placed before the name snapshot have no restaurant name
  assert.equal(isOrder({ ...m3, restaurant_name: null, delivery: null }), true);
});

for (const [name, broken] of [
  ["null", null],
  ["missing id", { ...order, order_id: undefined }],
  ["no items", { ...order, items: [] }],
  ["bad item", { ...order, items: [{ ...order.items[0], quantity: "3" }] }],
  ["bad total", { ...order, total: Infinity }],
  ["missing address", { ...order, delivery_address: null }],
  ["bad timestamp", { ...order, created_at: 42 }],
  ["unknown status", { ...order, status: "lost" }],
  ["status that is not a string", { ...order, status: 1 }],
  ["missing status history", { ...order, status_history: undefined }],
  ["status history that is not a list", { ...order, status_history: { status: "placed" } }],
  ["bad status history entry", { ...order, status_history: [{ status: "placed", at: 1 }] }],
  ["null status history entry", { ...order, status_history: [null] }],
  ["restaurant name that is not text", { ...order, restaurant_name: 101 }],
  ["delivery that is not an object", { ...order, delivery: "assigned" }],
  ["delivery without a status", { ...order, delivery: { delivery_id: 1, driver_name: null } }],
  ["delivery with a bad driver name", { ...order, delivery: { delivery_id: 1, status: "assigned", driver_name: 5 } }],
]) {
  test(`isOrder rejects an order with ${name}`, () => {
    assert.equal(isOrder(broken), false);
  });
}

test("fetchOrders reads the customer's orders", async () => {
  const calls = [];
  const orders = await fetchOrders(7, async (path) => {
    calls.push(path);
    return [order];
  });
  assert.deepEqual(calls, ["/customers/7/orders"]);
  assert.deepEqual(orders, [order]);
});

test("fetchOrders rejects a malformed list", async () => {
  await assert.rejects(fetchOrders(7, async () => [order, { order_id: 4 }]), ApiError);
  await assert.rejects(fetchOrders(7, async () => ({ orders: [] })), ApiError);
});

test("fetchOrder reads one order and passes API errors through", async () => {
  const calls = [];
  assert.deepEqual(await fetchOrder(7, 3, async (path) => {
    calls.push(path);
    return order;
  }), order);
  assert.deepEqual(calls, ["/customers/7/orders/3"]);

  const notFound = new ApiError("Order not found", { status: 404, detail: "Order not found" });
  await assert.rejects(fetchOrder(7, 99, async () => { throw notFound; }), notFound);
  await assert.rejects(fetchOrder(7, 3, async () => ({ ...order, items: [] })), ApiError);
});

test("isOrder accepts every lifecycle status and a missing restaurant name or delivery", () => {
  for (const status of ORDER_STATUSES) assert.equal(isOrder({ ...order, status }), true, status);
  // the base order has neither field, like an order from before #147 / #150
  assert.equal("restaurant_name" in order || "delivery" in order, false);
  assert.equal(isOrder({ ...order, restaurant_name: "Testaurant", delivery: null }), true);
  assert.equal(isOrder({ ...order, delivery: { delivery_id: 1, status: "pending", driver_name: null } }), true);
});

test("canCustomerCancel only offers cancellation for placed orders", () => {
  assert.equal(canCustomerCancel(order), true);
  for (const status of ORDER_STATUSES.filter((value) => value !== "placed")) {
    assert.equal(canCustomerCancel({ ...order, status }), false, status);
  }
});

test("cancelOrder posts to the customer's cancel route and returns the order", async () => {
  const cancelled = {
    ...order,
    status: "cancelled",
    status_history: [...order.status_history, { status: "cancelled", at: "2026-11-20T23:40:00Z" }],
  };
  const calls = [];
  const result = await cancelOrder(7, 3, async (path, options) => {
    calls.push([path, options]);
    return cancelled;
  });
  assert.deepEqual(calls, [["/customers/7/orders/3/cancel", { method: "POST" }]]);
  assert.deepEqual(result, cancelled);
});

test("cancelOrder passes API errors through and rejects a malformed order", async () => {
  const detail = "Cannot change order status from preparing to cancelled";
  const conflict = new ApiError(detail, { status: 409, detail });
  await assert.rejects(cancelOrder(7, 3, async () => { throw conflict; }), conflict);
  const notFound = new ApiError("Order not found", { status: 404, detail: "Order not found" });
  await assert.rejects(cancelOrder(7, 99, async () => { throw notFound; }), notFound);
  await assert.rejects(cancelOrder(7, 3, async () => ({ ...order, status: "gone" })),
    (error) => error instanceof ApiError && error.message === INVALID_ORDER);
});

test("historyEntries keeps the backend's oldest-first order with display labels", () => {
  const history = [
    { status: "placed", at: "2026-11-20T23:32:36.123456Z" },
    { status: "preparing", at: "2026-11-20T23:40:00Z" },
    { status: "ready_for_pickup", at: "2026-11-20T23:50:00Z" },
    { status: "cancelled", at: "2026-11-21T00:05:00Z" },
  ];
  assert.deepEqual(historyEntries({ ...order, status: "cancelled", status_history: history }), [
    { label: "Placed", at: "2026-11-20 23:32 UTC", datetime: "2026-11-20T23:32:36.123456Z" },
    { label: "Preparing", at: "2026-11-20 23:40 UTC", datetime: "2026-11-20T23:40:00Z" },
    { label: "Ready for pickup", at: "2026-11-20 23:50 UTC", datetime: "2026-11-20T23:50:00Z" },
    { label: "Cancelled", at: "2026-11-21 00:05 UTC", datetime: "2026-11-21T00:05:00Z" },
  ]);
});

test("restaurantText uses the name stored on the order, else the id", () => {
  assert.equal(restaurantText({ ...order, restaurant_name: "Testaurant" }), "Testaurant");
  assert.equal(restaurantText({ ...order, restaurant_name: null }), "Restaurant #101");
  assert.equal(restaurantText(order), "Restaurant #101");
});

test("deliveryText labels each delivery state and adds the driver when known", () => {
  assert.deepEqual(DELIVERY_LABELS, {
    pending: "Awaiting driver",
    assigned: "Driver assigned",
    picked_up: "Picked up",
    delivered: "Delivered",
    cancelled: "Delivery cancelled",
  });
  assert.equal(deliveryText(undefined), null);
  assert.equal(deliveryText(null), null);
  assert.equal(deliveryText({ delivery_id: 1, status: "pending", driver_name: null }), "Awaiting driver");
  assert.equal(deliveryText({ delivery_id: 1, status: "assigned", driver_name: "Dana Driver" }),
    "Driver assigned (driver: Dana Driver)");
  assert.equal(deliveryText({ delivery_id: 1, status: "picked_up", driver_name: "Dana Driver" }),
    "Picked up (driver: Dana Driver)");
  assert.equal(deliveryText({ delivery_id: 1, status: "cancelled", driver_name: null }), "Delivery cancelled");
  // unknown future states are shown as sent instead of breaking the page
  assert.equal(deliveryText({ delivery_id: 1, status: "constructor", driver_name: null }), "constructor");
});

test("orderIdFrom only accepts positive whole numbers", () => {
  assert.equal(orderIdFrom("?id=3"), 3);
  // no id means show the list
  assert.equal(orderIdFrom(""), null);
  for (const bad of ["?id=0", "?id=-1", "?id=1.5", "?id=abc", "?id=", "?id=03"]) {
    assert.equal(orderIdFrom(bad), false, bad);
  }
});

test("money and placedAt format for display only", () => {
  assert.equal(money(17), "$17.00");
  assert.equal(money(0.3), "$0.30");
  assert.equal(placedAt(order.created_at), "2026-11-20 23:32 UTC");
});
