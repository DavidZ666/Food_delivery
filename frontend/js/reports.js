// admin reports helpers (#158). no DOM code here so the node tests can import
// it; the page itself is reports-page.js. every number comes from the backend

import { ApiError, apiRequest } from "./api.js";
import { statusLabel } from "./order-status.js";
import { money } from "./orders.js";

export const REPORT_PATHS = Object.freeze({
  revenue: "/reports/revenue-by-restaurant",
  items: "/reports/top-menu-items?limit=10",
  statuses: "/reports/order-status-counts",
});

export const INVALID_REPORT = "The server returned an invalid report.";

// page gate only, the API still answers 403 for any other role
export const canReadReports = (role) => role === "admin";

const isRecord = (value) => value !== null && typeof value === "object";
const isId = (value) => Number.isSafeInteger(value) && value > 0;
const isCount = (value) => Number.isSafeInteger(value) && value >= 0;
const isAmount = (value) => typeof value === "number" && Number.isFinite(value);

const isRevenueRow = (row) => isRecord(row) && isId(row.restaurant_id) &&
  typeof row.restaurant_name === "string" && isCount(row.delivered_orders) && isAmount(row.revenue);

const isItemRow = (row) => isRecord(row) && isId(row.product_id) &&
  typeof row.name === "string" && isCount(row.quantity) && isCount(row.order_count);

const isStatusRow = (row) => isRecord(row) && typeof row.status === "string" && isCount(row.count);

function checked(rows, isRow) {
  if (!Array.isArray(rows) || !rows.every(isRow)) throw new ApiError(INVALID_REPORT);
  return rows;
}

export async function fetchReports(request = apiRequest) {
  const [revenue, items, statuses] = await Promise.all([
    request(REPORT_PATHS.revenue),
    request(REPORT_PATHS.items),
    request(REPORT_PATHS.statuses),
  ]);
  return {
    revenue: checked(revenue, isRevenueRow),
    items: checked(items, isItemRow),
    statuses: checked(statuses, isStatusRow),
  };
}

// one array of cell strings per table row, in the order the API sent them
export const revenueRows = (report) =>
  report.map((row) => [row.restaurant_name, String(row.delivered_orders), money(row.revenue)]);

export const itemRows = (report) =>
  report.map((row) => [row.name, String(row.quantity), String(row.order_count)]);

export const statusRows = (report) =>
  report.map((row) => [statusLabel(row.status), String(row.count)]);
