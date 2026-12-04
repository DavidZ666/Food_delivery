import test from "node:test";
import assert from "node:assert/strict";
import { ApiError } from "../../frontend/js/api.js";
import {
  DELIVERY_LABELS,
  addressText,
  advanceDelivery,
  assignDriver,
  canDispatch,
  canDriveDeliveries,
  cancelDelivery,
  createDelivery,
  deliveryLabel,
  deliveryRestaurant,
  dispatchActions,
  driverAction,
  fetchDeliveries,
  fetchDrivers,
  fetchMyDeliveries,
  fetchReadyOrders,
  isActiveDelivery,
  isDelivery,
  isDriver,
  needsDelivery,
  splitByActive,
} from "../../frontend/js/deliveries.js";

const STATUSES = ["pending", "assigned", "picked_up", "delivered", "cancelled"];
const address = { address: "1 Main St", city: "Kelowna", province: "BC", postal_code: "V1V 1V1" };

const delivery = {
  delivery_id: 5,
  order_id: 3,
  restaurant_id: 101,
  restaurant_name: "Testaurant",
  delivery_address: address,
  driver_id: null,
  driver_name: null,
  status: "pending",
  status_history: [{ status: "pending", at: "2026-12-02T06:10:00Z" }],
};
const assigned = { ...delivery, driver_id: 4, driver_name: "Dana Driver", status: "assigned" };
const withStatus = (status) => ({ ...assigned, status });

const order = {
  order_id: 3,
  customer_id: 7,
  restaurant_id: 101,
  restaurant_name: "Testaurant",
  delivery_address: address,
  items: [{ product_id: 1, name: "Taco", unit_price: 5, quantity: 3, line_total: 15 }],
  subtotal: 15,
  total: 15,
  status: "ready_for_pickup",
  status_history: [{ status: "placed", at: "2026-12-02T06:00:00Z" }],
  delivery: null,
  created_at: "2026-12-02T06:00:00Z",
};
const driver = { id: 4, name: "Dana Driver", phone: "250-555-0104" };

// fake API that records every call and returns the given answer
function fake(answer) {
  const calls = [];
  const request = async (path, options) => {
    calls.push([path, options]);
    if (answer instanceof Error) throw answer;
    return answer;
  };
  return { calls, request };
}

test("every delivery status has a label", () => {
  assert.deepEqual(DELIVERY_LABELS, {
    pending: "Awaiting driver",
    assigned: "Driver assigned",
    picked_up: "Picked up",
    delivered: "Delivered",
    cancelled: "Delivery cancelled",
  });
  assert.deepEqual(Object.keys(DELIVERY_LABELS), STATUSES);
  assert.equal(deliveryLabel("picked_up"), "Picked up");
  // unknown values are shown as they are, never as an inherited property
  assert.equal(deliveryLabel("lost"), "lost");
  assert.equal(deliveryLabel("toString"), "toString");
});

test("isDelivery accepts the API read model", () => {
  assert.equal(isDelivery(delivery), true);
  assert.equal(isDelivery(assigned), true);
  assert.equal(isDelivery({ ...delivery, restaurant_name: null }), true);
  for (const status of STATUSES) assert.equal(isDelivery(withStatus(status)), true, status);
});

test("isDelivery rejects malformed deliveries", () => {
  const broken = [
    null, [], "delivery",
    { ...delivery, delivery_id: 0 },
    { ...delivery, order_id: "3" },
    { ...delivery, restaurant_id: undefined },
    { ...delivery, status: "lost" },
    { ...delivery, status: "constructor" },
    { ...delivery, delivery_address: null },
    { ...delivery, delivery_address: { ...address, city: 5 } },
    { ...delivery, driver_id: -1 },
    { ...delivery, driver_name: 7 },
    { ...delivery, restaurant_name: 1 },
    { ...delivery, status_history: null },
  ];
  for (const value of broken) assert.equal(isDelivery(value), false, JSON.stringify(value));
});

test("isDriver needs an id, name and phone", () => {
  assert.equal(isDriver(driver), true);
  for (const value of [null, { ...driver, id: 0 }, { ...driver, name: null }, { id: 4, name: "Dana" }]) {
    assert.equal(isDriver(value), false, JSON.stringify(value));
  }
});

test("needsDelivery: ready orders without a delivery, or whose latest one was cancelled", () => {
  assert.equal(needsDelivery(order), true);
  assert.equal(needsDelivery({ ...order, delivery: undefined }), true);
  assert.equal(needsDelivery({ ...order, delivery: { delivery_id: 5, status: "cancelled", driver_name: null } }), true);
  for (const status of ["pending", "assigned", "picked_up", "delivered"]) {
    assert.equal(needsDelivery({ ...order, delivery: { delivery_id: 5, status, driver_name: null } }), false, status);
  }
  for (const status of ["placed", "preparing", "out_for_delivery", "delivered", "cancelled"]) {
    assert.equal(needsDelivery({ ...order, status }), false, status);
  }
});

test("dispatch can assign and cancel only before pickup", () => {
  assert.deepEqual(dispatchActions(withStatus("pending")), ["assign", "cancel"]);
  assert.deepEqual(dispatchActions(withStatus("assigned")), ["assign", "cancel"]);
  for (const status of ["picked_up", "delivered", "cancelled"]) {
    assert.deepEqual(dispatchActions(withStatus(status)), [], status);
  }
});

test("drivers pick up assigned deliveries and complete picked-up ones", () => {
  assert.deepEqual(driverAction(withStatus("assigned")), { status: "picked_up", label: "Mark picked up" });
  assert.deepEqual(driverAction(withStatus("picked_up")), { status: "delivered", label: "Mark delivered" });
  for (const status of ["pending", "delivered", "cancelled", "constructor", "__proto__"]) {
    assert.equal(driverAction(withStatus(status)), null, status);
  }
});

test("active deliveries come first on the driver page", () => {
  const list = STATUSES.map((status, index) => ({ ...withStatus(status), delivery_id: index + 1 }));
  assert.deepEqual(list.filter(isActiveDelivery).map((item) => item.status), ["pending", "assigned", "picked_up"]);
  const { active, completed } = splitByActive(list);
  assert.deepEqual(active.map((item) => item.delivery_id), [1, 2, 3]);
  assert.deepEqual(completed.map((item) => item.delivery_id), [4, 5]);
  assert.deepEqual(splitByActive([]), { active: [], completed: [] });
});

test("page gates: admins dispatch, drivers deliver", () => {
  assert.equal(canDispatch("admin"), true);
  assert.equal(canDriveDeliveries("driver"), true);
  for (const role of ["customer", "restaurant_owner", "driver", null, undefined, ""]) {
    assert.equal(canDispatch(role), false, String(role));
  }
  for (const role of ["customer", "restaurant_owner", "admin", null, undefined, ""]) {
    assert.equal(canDriveDeliveries(role), false, String(role));
  }
});

test("card text uses the delivery's snapshot", () => {
  assert.equal(deliveryRestaurant(delivery), "Testaurant");
  assert.equal(deliveryRestaurant({ ...delivery, restaurant_name: null }), "Restaurant #101");
  assert.equal(addressText(address), "1 Main St, Kelowna, BC V1V 1V1");
});

test("list fetchers use plain GET requests on the documented paths", async () => {
  const cases = [
    [fetchReadyOrders, "/orders?status=ready_for_pickup", [order]],
    [fetchDeliveries, "/deliveries", [delivery, assigned]],
    [fetchDrivers, "/drivers", [driver]],
    [fetchMyDeliveries, "/drivers/me/deliveries", [assigned]],
  ];
  for (const [fetcher, path, answer] of cases) {
    const { calls, request } = fake(answer);
    assert.deepEqual(await fetcher(request), answer, path);
    assert.deepEqual(calls, [[path, undefined]], path);
  }
});

test("list fetchers reject malformed responses", async () => {
  const cases = [
    [fetchReadyOrders, [order, { order_id: 4 }]],
    [fetchDeliveries, [delivery, { delivery_id: 6 }]],
    [fetchDrivers, [{ id: 4 }]],
    [fetchMyDeliveries, { deliveries: [delivery] }],
  ];
  for (const [fetcher, answer] of cases) {
    await assert.rejects(fetcher(fake(answer).request), ApiError, fetcher.name);
    await assert.rejects(fetcher(fake(null).request), ApiError, fetcher.name);
  }
});

test("createDelivery posts to the order without a body", async () => {
  const { calls, request } = fake(delivery);
  assert.deepEqual(await createDelivery(3, request), delivery);
  assert.deepEqual(calls, [["/orders/3/deliveries", { method: "POST" }]]);
});

test("assignDriver puts the driver id", async () => {
  const { calls, request } = fake(assigned);
  assert.deepEqual(await assignDriver(5, 4, request), assigned);
  assert.deepEqual(calls, [["/deliveries/5/driver", { method: "PUT", body: { driver_id: 4 } }]]);
});

test("cancelDelivery posts to the cancel route without a body", async () => {
  const cancelled = withStatus("cancelled");
  const { calls, request } = fake(cancelled);
  assert.deepEqual(await cancelDelivery(5, request), cancelled);
  assert.deepEqual(calls, [["/deliveries/5/cancel", { method: "POST" }]]);
});

test("advanceDelivery posts the next step", async () => {
  for (const status of ["picked_up", "delivered"]) {
    const updated = withStatus(status);
    const { calls, request } = fake(updated);
    assert.deepEqual(await advanceDelivery(5, status, request), updated);
    assert.deepEqual(calls, [["/deliveries/5/status", { method: "POST", body: { status } }]]);
  }
});

test("advanceDelivery refuses steps a driver cannot take without calling the API", async () => {
  const { calls, request } = fake(assigned);
  for (const status of ["pending", "assigned", "cancelled", "out_for_delivery", "", undefined]) {
    await assert.rejects(advanceDelivery(5, status, request), ApiError, String(status));
  }
  assert.deepEqual(calls, []);
});

test("action helpers reject an invalid delivery response", async () => {
  await assert.rejects(createDelivery(3, fake(null).request), ApiError);
  await assert.rejects(assignDriver(5, 4, fake({ ...assigned, status: "lost" }).request), ApiError);
  await assert.rejects(cancelDelivery(5, fake(order).request), ApiError);
  await assert.rejects(advanceDelivery(5, "picked_up", fake({}).request), ApiError);
});

test("403 and 409 errors pass through unchanged so the page can announce them", async () => {
  const forbidden = new ApiError("This account is not allowed to do that.", { status: 403, detail: "Forbidden" });
  const conflict = new ApiError("Order already has an active delivery",
    { status: 409, detail: "Order already has an active delivery" });
  await assert.rejects(fetchDeliveries(fake(forbidden).request), forbidden);
  await assert.rejects(fetchMyDeliveries(fake(forbidden).request), forbidden);
  await assert.rejects(createDelivery(3, fake(conflict).request), conflict);
  await assert.rejects(assignDriver(5, 4, fake(conflict).request), conflict);
  await assert.rejects(cancelDelivery(5, fake(conflict).request), conflict);
  await assert.rejects(advanceDelivery(5, "delivered", fake(forbidden).request), forbidden);
});
