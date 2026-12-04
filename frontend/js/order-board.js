// management order board helpers (#142). no DOM code here so the node tests
// can import it; the page itself is manage-orders.js

import { ApiError, apiRequest } from "./api.js";
import { ORDER_STATUSES } from "./order-status.js";
import { INVALID_ORDER, isOrder } from "./orders.js";

// the backend owns the rules, these only decide which buttons to show
export const MANAGEMENT_ACTIONS = Object.freeze({
  placed: Object.freeze({ status: "preparing", label: "Start preparing" }),
  preparing: Object.freeze({ status: "ready_for_pickup", label: "Mark ready for pickup" }),
});

export const nextManagementAction = (order) =>
  Object.hasOwn(MANAGEMENT_ACTIONS, order.status) ? MANAGEMENT_ACTIONS[order.status] : null;

export const canManagementCancel = (order) => order.status === "placed" || order.status === "preparing";

// page gate only, the API still answers 403 for any other role
export const canManageOrders = (role) => role === "restaurant_owner" || role === "admin";

// "" means every status
export async function fetchBoard(status = "", request = apiRequest) {
  if (status && !ORDER_STATUSES.includes(status)) throw new ApiError("Unknown order status.");
  const orders = await request(status ? `/orders?status=${status}` : "/orders");
  if (!Array.isArray(orders) || !orders.every(isOrder)) {
    throw new ApiError("The server returned an invalid order list.");
  }
  return orders;
}

export async function advanceOrder(orderId, status, request = apiRequest) {
  const order = await request(`/orders/${orderId}/status`, { method: "POST", body: { status } });
  if (!isOrder(order)) throw new ApiError(INVALID_ORDER);
  return order;
}

export async function cancelAsManagement(orderId, request = apiRequest) {
  const order = await request(`/orders/${orderId}/cancel`, { method: "POST" });
  if (!isOrder(order)) throw new ApiError(INVALID_ORDER);
  return order;
}

// "3 × Taco, 1 × Churro"
export const itemSummary = (order) =>
  order.items.map((item) => `${item.quantity} × ${item.name}`).join(", ");

// orders placed before the name snapshot (#147) only carry the id
export const restaurantText = (order) =>
  typeof order.restaurant_name === "string" ? order.restaurant_name : `Restaurant #${order.restaurant_id}`;
