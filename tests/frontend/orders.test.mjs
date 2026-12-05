import test from "node:test";
import assert from "node:assert/strict";
import { ApiError } from "../../frontend/js/api.js";
import {
  fetchOrder,
  fetchOrders,
  canCustomerCancel,
  cancelOrder,
  historyEntries,
  isOrder,
  money,
  orderIdFrom,
  placedAt,
} from "../../frontend/js/orders.js";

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
  status_history: [{ status: "placed", at: "2026-11-20T23:32:36.123456Z" }],
  created_at: "2026-11-20T23:32:36.123456Z",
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

for (const value of ["preparing", "ready_for_pickup", "out_for_delivery", "delivered", "cancelled"]) {
  test(`customer cannot cancel ${value}`, () => {
    assert.equal(canCustomerCancel({ ...order, status: value }), false);
  });
}

test("customer can cancel a placed order; request uses POST without a body", async () => {
  assert.equal(canCustomerCancel(order), true);
  const cancelled = { ...order, status: "cancelled" };
  assert.equal(await cancelOrder(7, 3, async (path, options) => {
    assert.equal(path, "/customers/7/orders/3/cancel");
    assert.deepEqual(options, { method: "POST" });
    return cancelled;
  }), cancelled);
  await assert.rejects(cancelOrder(7, 3, async () => ({})), ApiError);
  const conflict = new ApiError("Cannot cancel", { status: 409 });
  await assert.rejects(cancelOrder(7, 3, async () => { throw conflict; }), conflict);
});

test("historyEntries preserves timeline order and formats labels and dates", () => {
  assert.deepEqual(historyEntries({ status_history: [
    { status: "placed", at: "2026-11-20T23:32:36Z" },
    { status: "ready_for_pickup", at: "2026-11-20T23:42:00Z" },
  ] }), [
    { label: "Placed", at: "2026-11-20 23:32 UTC" },
    { label: "Ready for pickup", at: "2026-11-20 23:42 UTC" },
  ]);
});

for (const fields of [
  { status: "unknown" }, { status_history: null }, { status_history: undefined },
  { status_history: [null] }, { status_history: [{ status: "placed", at: 42 }] },
  { restaurant_name: 42 }, { delivery: [] }, { delivery: {} },
  { delivery: { status: 42 } }, { delivery: { status: "assigned", driver_name: 42 } },
]) {
  test(`isOrder rejects invalid M3 fields ${JSON.stringify(fields)}`, () => {
    assert.equal(isOrder({ ...order, ...fields }), false);
  });
}
