import test from "node:test";
import assert from "node:assert/strict";
import { ApiError } from "../../frontend/js/api.js";
import { ORDER_STATUSES } from "../../frontend/js/order-status.js";
import {
  REPORT_PATHS,
  canReadReports,
  fetchReports,
  itemRows,
  revenueRows,
  statusRows,
} from "../../frontend/js/reports.js";

const revenue = [
  { restaurant_id: 2, restaurant_name: "McTest", delivered_orders: 3, revenue: 45.5 },
  { restaurant_id: 1, restaurant_name: "Testaurant", delivered_orders: 1, revenue: 7 },
];
const items = [
  { product_id: 4, name: "Taco", quantity: 9, order_count: 3 },
  { product_id: 1, name: "Churro", quantity: 2, order_count: 2 },
];
const statuses = ORDER_STATUSES.map((status, index) => ({ status, count: index }));

// fake API: answers each report path, and records the paths it was asked for
function fakeRequest(overrides = {}) {
  const calls = [];
  const answers = {
    [REPORT_PATHS.revenue]: revenue,
    [REPORT_PATHS.items]: items,
    [REPORT_PATHS.statuses]: statuses,
    ...overrides,
  };
  const request = async (path, options) => {
    calls.push([path, options]);
    if (!Object.hasOwn(answers, path)) throw new Error(`unexpected path ${path}`);
    const answer = answers[path];
    if (answer instanceof Error) throw answer;
    return answer;
  };
  return { calls, request };
}

test("reports are read from the three admin endpoints", () => {
  assert.deepEqual(REPORT_PATHS, {
    revenue: "/reports/revenue-by-restaurant",
    items: "/reports/top-menu-items?limit=10",
    statuses: "/reports/order-status-counts",
  });
});

test("only admins read reports", () => {
  assert.equal(canReadReports("admin"), true);
  for (const role of ["restaurant_owner", "customer", "driver", null, undefined]) {
    assert.equal(canReadReports(role), false, String(role));
  }
});

test("fetchReports loads all three reports with plain GET requests", async () => {
  const { calls, request } = fakeRequest();
  assert.deepEqual(await fetchReports(request), { revenue, items, statuses });
  assert.deepEqual(calls.map(([path]) => path).sort(), Object.values(REPORT_PATHS).sort());
  assert.ok(calls.every(([, options]) => options === undefined));
});

test("fetchReports accepts empty reports", async () => {
  const { request } = fakeRequest({ [REPORT_PATHS.revenue]: [], [REPORT_PATHS.items]: [] });
  assert.deepEqual(await fetchReports(request), { revenue: [], items: [], statuses });
});

for (const [name, path, broken] of [
  ["revenue that is not a list", REPORT_PATHS.revenue, { rows: revenue }],
  ["revenue without a name", REPORT_PATHS.revenue, [{ ...revenue[0], restaurant_name: null }]],
  ["revenue with a string amount", REPORT_PATHS.revenue, [{ ...revenue[0], revenue: "45.50" }]],
  ["revenue with a negative count", REPORT_PATHS.revenue, [{ ...revenue[0], delivered_orders: -1 }]],
  ["revenue with a bad id", REPORT_PATHS.revenue, [{ ...revenue[0], restaurant_id: 0 }]],
  ["items that are null", REPORT_PATHS.items, null],
  ["an item without a name", REPORT_PATHS.items, [{ ...items[0], name: undefined }]],
  ["an item with a fractional quantity", REPORT_PATHS.items, [{ ...items[0], quantity: 1.5 }]],
  ["an item with a bad order count", REPORT_PATHS.items, [{ ...items[0], order_count: "3" }]],
  ["a status without a count", REPORT_PATHS.statuses, [{ status: "placed" }]],
  ["a status that is not a string", REPORT_PATHS.statuses, [{ status: 1, count: 1 }]],
  ["a null status row", REPORT_PATHS.statuses, [null]],
]) {
  test(`fetchReports rejects ${name}`, async () => {
    const { request } = fakeRequest({ [path]: broken });
    await assert.rejects(fetchReports(request), (error) =>
      error instanceof ApiError && error.message === "The server returned an invalid report.");
  });
}

test("fetchReports passes API errors through", async () => {
  const forbidden = new ApiError("This account is not allowed to do that.", { status: 403 });
  const { request } = fakeRequest({ [REPORT_PATHS.items]: forbidden });
  await assert.rejects(fetchReports(request), forbidden);
});

test("revenueRows formats names, counts and money", () => {
  assert.deepEqual(revenueRows(revenue), [
    ["McTest", "3", "$45.50"],
    ["Testaurant", "1", "$7.00"],
  ]);
});

test("itemRows formats names, quantities and order counts", () => {
  assert.deepEqual(itemRows(items), [
    ["Taco", "9", "3"],
    ["Churro", "2", "2"],
  ]);
});

test("statusRows uses the shared status labels and keeps the API order", () => {
  assert.deepEqual(statusRows(statuses), [
    ["Placed", "0"],
    ["Preparing", "1"],
    ["Ready for pickup", "2"],
    ["Out for delivery", "3"],
    ["Delivered", "4"],
    ["Cancelled", "5"],
  ]);
  // an unknown status still shows as itself
  assert.deepEqual(statusRows([{ status: "on_hold", count: 2 }]), [["on_hold", "2"]]);
});

test("row builders return no rows for empty reports", () => {
  assert.deepEqual(revenueRows([]), []);
  assert.deepEqual(itemRows([]), []);
  assert.deepEqual(statusRows([]), []);
});
