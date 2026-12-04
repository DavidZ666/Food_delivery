// order helpers (#97) shared by the checkout confirmation and the orders page.
// no DOM code here so the node tests can import it

import { ApiError, apiRequest } from "./api.js";
import { ORDER_STATUSES, statusLabel } from "./order-status.js";

export const INVALID_ORDER = "The server returned an invalid order.";

const isAmount = (value) => typeof value === "number" && Number.isFinite(value);
const isId = (value) => Number.isSafeInteger(value) && value > 0;

function isOrderItem(item) {
  return item !== null && typeof item === "object" &&
    isId(item.product_id) &&
    typeof item.name === "string" &&
    Number.isSafeInteger(item.quantity) &&
    isAmount(item.unit_price) &&
    isAmount(item.line_total);
}

const isStatusChange = (change) => change !== null && typeof change === "object" &&
  typeof change.status === "string" && typeof change.at === "string";

// restaurant_name is missing or null on orders placed before the snapshot (#147),
// delivery is missing or null until a delivery exists (#150)
const isOptionalText = (value) => value === undefined || value === null || typeof value === "string";
const isOptionalDelivery = (delivery) => delivery === undefined || delivery === null ||
  (typeof delivery === "object" && typeof delivery.status === "string" && isOptionalText(delivery.driver_name));

// check the response shape before showing it, same idea as isCart in cart.js
export function isOrder(order) {
  return order !== null && typeof order === "object" &&
    isId(order.order_id) &&
    isId(order.restaurant_id) &&
    Array.isArray(order.items) && order.items.length > 0 && order.items.every(isOrderItem) &&
    isAmount(order.subtotal) &&
    isAmount(order.total) &&
    ORDER_STATUSES.includes(order.status) &&
    Array.isArray(order.status_history) && order.status_history.every(isStatusChange) &&
    isOptionalText(order.restaurant_name) &&
    isOptionalDelivery(order.delivery) &&
    typeof order.created_at === "string" &&
    order.delivery_address !== null && typeof order.delivery_address === "object";
}

export async function fetchOrders(customerId, request = apiRequest) {
  const orders = await request(`/customers/${customerId}/orders`);
  if (!Array.isArray(orders) || !orders.every(isOrder)) {
    throw new ApiError("The server returned an invalid order list.");
  }
  return orders;
}

export async function fetchOrder(customerId, orderId, request = apiRequest) {
  const order = await request(`/customers/${customerId}/orders/${orderId}`);
  if (!isOrder(order)) throw new ApiError(INVALID_ORDER);
  return order;
}

// customers may only cancel before the restaurant starts preparing (#144).
// this only decides whether to show the button, the backend still checks
export const canCustomerCancel = (order) => order.status === "placed";

export async function cancelOrder(customerId, orderId, request = apiRequest) {
  const order = await request(`/customers/${customerId}/orders/${orderId}/cancel`, { method: "POST" });
  if (!isOrder(order)) throw new ApiError(INVALID_ORDER);
  return order;
}

// the name stored on the order at checkout, so renaming the restaurant later
// never changes old orders. older orders only carry the id
export const restaurantText = (order) =>
  typeof order.restaurant_name === "string" ? order.restaurant_name : `Restaurant #${order.restaurant_id}`;

// ?id=3 -> 3, no id -> null (show the list), anything else -> false
export function orderIdFrom(search) {
  const id = new URLSearchParams(search).get("id");
  if (id === null) return null;
  return /^[1-9]\d*$/.test(id) ? Number(id) : false;
}

// formatting only, the amounts all come from the backend
export const money = (value) => `$${value.toFixed(2)}`;

// "2026-11-20T23:32:36.123Z" -> "2026-11-20 23:32 UTC"
export const placedAt = (createdAt) => `${createdAt.slice(0, 16).replace("T", " ")} UTC`;

// status_history is oldest first, keep that order on screen
export const historyEntries = (order) => order.status_history.map((change) => ({
  label: statusLabel(change.status),
  at: placedAt(change.at),
  datetime: change.at,
}));

export const DELIVERY_LABELS = Object.freeze({
  pending: "Awaiting driver",
  assigned: "Driver assigned",
  picked_up: "Picked up",
  delivered: "Delivered",
  cancelled: "Delivery cancelled",
});

// "Driver assigned (driver: Dana Driver)", or null when there is no delivery yet
export function deliveryText(delivery) {
  if (delivery === undefined || delivery === null) return null;
  const label = Object.hasOwn(DELIVERY_LABELS, delivery.status) ? DELIVERY_LABELS[delivery.status] : delivery.status;
  return typeof delivery.driver_name === "string" && delivery.driver_name
    ? `${label} (driver: ${delivery.driver_name})`
    : label;
}
