import test from "node:test";
import assert from "node:assert/strict";
import { ApiError } from "../../frontend/js/api.js";
import { ORDER_STATUSES } from "../../frontend/js/order-status.js";
import {
  MANAGEMENT_ACTIONS,
  advanceOrder,
  canManageOrders,
  canManagementCancel,
  cancelAsManagement,
  fetchBoard,
  itemSummary,
  nextManagementAction,
  restaurantText,
} from "../../frontend/js/order-board.js";

const order = {
  order_id: 3,
  customer_id: 7,
  restaurant_id: 101,
  restaurant_name: "Testaurant",
  delivery_address: { address: "1 Main St", city: "Kelowna", province: "BC", postal_code: "V1V 1V1" },
  items: [
    { product_id: 1, name: "Taco", unit_price: 5, quantity: 3, line_total: 15 },
    { product_id: 2, name: "Churro", unit_price: 2, quantity: 1, line_total: 2 },
  ],
  subtotal: 17,
  total: 17,
  status: "placed",
  status_history: [{ status: "placed", at: "2026-11-20T23:32:36.123456Z" }],
  delivery: null,
  created_at: "2026-11-20T23:32:36.123456Z",
};

const withStatus = (status) => ({ ...order, status });

test("management moves placed to preparing and preparing to ready for pickup", () => {
  assert.deepEqual(MANAGEMENT_ACTIONS, {
    placed: { status: "preparing", label: "Start preparing" },
    preparing: { status: "ready_for_pickup", label: "Mark ready for pickup" },
  });
  assert.deepEqual(nextManagementAction(withStatus("placed")),
    { status: "preparing", label: "Start preparing" });
  assert.deepEqual(nextManagementAction(withStatus("preparing")),
    { status: "ready_for_pickup", label: "Mark ready for pickup" });
});

test("delivery and finished statuses have no management action", () => {
  for (const status of ["ready_for_pickup", "out_for_delivery", "delivered", "cancelled",
    "constructor", "__proto__", "toString"]) {
    assert.equal(nextManagementAction(withStatus(status)), null, status);
  }
});

test("management can cancel only placed or preparing orders", () => {
  const cancellable = ORDER_STATUSES.filter((status) => canManagementCancel(withStatus(status)));
  assert.deepEqual(cancellable, ["placed", "preparing"]);
});

test("only restaurant owners and admins use the board", () => {
  assert.equal(canManageOrders("restaurant_owner"), true);
  assert.equal(canManageOrders("admin"), true);
  for (const role of ["customer", "driver", undefined, null, ""]) {
    assert.equal(canManageOrders(role), false, String(role));
  }
});

test("fetchBoard reads every order without a filter", async () => {
  const calls = [];
  const orders = await fetchBoard("", async (path, options) => {
    calls.push([path, options]);
    return [order];
  });
  assert.deepEqual(calls, [["/orders", undefined]]);
  assert.deepEqual(orders, [order]);

  calls.length = 0;
  await fetchBoard(undefined, async (path) => {
    calls.push(path);
    return [];
  });
  assert.deepEqual(calls, ["/orders"]);
});

test("fetchBoard filters by a known status", async () => {
  const calls = [];
  for (const status of ORDER_STATUSES) {
    await fetchBoard(status, async (path) => {
      calls.push(path);
      return [];
    });
  }
  assert.deepEqual(calls, ORDER_STATUSES.map((status) => `/orders?status=${status}`));
});

test("fetchBoard refuses an unknown status without calling the API", async () => {
  let called = false;
  const request = async () => {
    called = true;
    return [];
  };
  for (const status of ["shipped", "placed&restaurant_id=1", "__proto__"]) {
    await assert.rejects(fetchBoard(status, request), ApiError);
  }
  assert.equal(called, false);
});

test("fetchBoard rejects a malformed order list", async () => {
  await assert.rejects(fetchBoard("", async () => [order, { order_id: 4 }]), ApiError);
  await assert.rejects(fetchBoard("", async () => ({ orders: [order] })), ApiError);
  await assert.rejects(fetchBoard("", async () => null), ApiError);
});

test("fetchBoard passes API errors through", async () => {
  const forbidden = new ApiError("This account is not allowed to do that.", { status: 403 });
  await assert.rejects(fetchBoard("", async () => { throw forbidden; }), forbidden);
});

test("advanceOrder posts the target status and returns the updated order", async () => {
  const calls = [];
  const updated = withStatus("preparing");
  assert.deepEqual(await advanceOrder(3, "preparing", async (path, options) => {
    calls.push([path, options]);
    return updated;
  }), updated);
  assert.deepEqual(calls, [["/orders/3/status", { method: "POST", body: { status: "preparing" } }]]);
});

test("advanceOrder passes a 409 through and rejects an invalid response", async () => {
  const conflict = new ApiError("Cannot change order status from placed to ready_for_pickup",
    { status: 409, detail: "Cannot change order status from placed to ready_for_pickup" });
  await assert.rejects(advanceOrder(3, "ready_for_pickup", async () => { throw conflict; }), conflict);
  await assert.rejects(advanceOrder(3, "preparing", async () => ({ ...order, items: [] })), ApiError);
});

test("cancelAsManagement posts to the cancel route without a body", async () => {
  const calls = [];
  const cancelled = withStatus("cancelled");
  assert.deepEqual(await cancelAsManagement(3, async (path, options) => {
    calls.push([path, options]);
    return cancelled;
  }), cancelled);
  assert.deepEqual(calls, [["/orders/3/cancel", { method: "POST" }]]);
});

test("cancelAsManagement passes a 409 through and rejects an invalid response", async () => {
  const conflict = new ApiError("Cannot cancel", { status: 409, detail: "Cannot cancel" });
  await assert.rejects(cancelAsManagement(3, async () => { throw conflict; }), conflict);
  await assert.rejects(cancelAsManagement(3, async () => null), ApiError);
});

test("card text uses the order's own snapshot", () => {
  assert.equal(itemSummary(order), "3 × Taco, 1 × Churro");
  assert.equal(restaurantText(order), "Testaurant");
  // orders placed before the name snapshot only have the id
  assert.equal(restaurantText({ ...order, restaurant_name: null }), "Restaurant #101");
  assert.equal(restaurantText({ ...order, restaurant_name: undefined }), "Restaurant #101");
});
