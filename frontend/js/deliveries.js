// delivery helpers for the dispatch page and the driver page (#154). no DOM
// code here so the node tests can import it; the pages are dispatch.js and
// my-deliveries.js. the backend still checks every role and step

import { ApiError, apiRequest } from "./api.js";
import { isOrder } from "./orders.js";

export const DELIVERY_LABELS = Object.freeze({
  pending: "Awaiting driver",
  assigned: "Driver assigned",
  picked_up: "Picked up",
  delivered: "Delivered",
  cancelled: "Delivery cancelled",
});

export const INVALID_DELIVERY = "The server returned an invalid delivery.";
export const INVALID_DELIVERY_LIST = "The server returned an invalid delivery list.";

const ACTIVE_STATUSES = ["pending", "assigned", "picked_up"];
const DRIVER_STEPS = ["picked_up", "delivered"];

const isRecord = (value) => value !== null && typeof value === "object";
const isId = (value) => Number.isSafeInteger(value) && value > 0;
const isText = (value) => typeof value === "string";
const isOptionalText = (value) => value === null || isText(value);
const isKnownStatus = (status) => isText(status) && Object.hasOwn(DELIVERY_LABELS, status);

const isAddress = (address) => isRecord(address) &&
  isText(address.address) && isText(address.city) &&
  isText(address.province) && isText(address.postal_code);

// check the response shape before showing it, same idea as isOrder
export function isDelivery(value) {
  return isRecord(value) &&
    isId(value.delivery_id) &&
    isId(value.order_id) &&
    isId(value.restaurant_id) &&
    isOptionalText(value.restaurant_name) &&
    isAddress(value.delivery_address) &&
    (value.driver_id === null || isId(value.driver_id)) &&
    isOptionalText(value.driver_name) &&
    isKnownStatus(value.status) &&
    Array.isArray(value.status_history);
}

export const isDriver = (value) => isRecord(value) && isId(value.id) && isText(value.name) && isText(value.phone);

export const deliveryLabel = (status) => isKnownStatus(status) ? DELIVERY_LABELS[status] : status;

export const isActiveDelivery = (delivery) => ACTIVE_STATUSES.includes(delivery.status);

// page gates only, the API still answers 403 for any other role
export const canDispatch = (role) => role === "admin";
export const canDriveDeliveries = (role) => role === "driver";

// the order's delivery is the latest one; a cancelled one may be replaced
export const needsDelivery = (order) => order.status === "ready_for_pickup" &&
  (!order.delivery || order.delivery.status === "cancelled");

// assign and cancel are only allowed before pickup
export const dispatchActions = (delivery) =>
  ["pending", "assigned"].includes(delivery.status) ? ["assign", "cancel"] : [];

const DRIVER_ACTIONS = Object.freeze({
  assigned: Object.freeze({ status: "picked_up", label: "Mark picked up" }),
  picked_up: Object.freeze({ status: "delivered", label: "Mark delivered" }),
});

export const driverAction = (delivery) =>
  Object.hasOwn(DRIVER_ACTIONS, delivery.status) ? DRIVER_ACTIONS[delivery.status] : null;

// the driver page lists active deliveries first, then finished ones, each in
// the order the API sent them (ascending delivery_id)
export function splitByActive(deliveries) {
  return {
    active: deliveries.filter(isActiveDelivery),
    completed: deliveries.filter((delivery) => !isActiveDelivery(delivery)),
  };
}

// deliveries carry the restaurant name snapshot from checkout; older orders may not
export const deliveryRestaurant = (delivery) =>
  isText(delivery.restaurant_name) ? delivery.restaurant_name : `Restaurant #${delivery.restaurant_id}`;

export const addressText = (address) =>
  `${address.address}, ${address.city}, ${address.province} ${address.postal_code}`;

function checkedList(value, isItem, message) {
  if (!Array.isArray(value) || !value.every(isItem)) throw new ApiError(message);
  return value;
}

function checkedDelivery(value) {
  if (!isDelivery(value)) throw new ApiError(INVALID_DELIVERY);
  return value;
}

export async function fetchReadyOrders(request = apiRequest) {
  return checkedList(await request("/orders?status=ready_for_pickup"), isOrder,
    "The server returned an invalid order list.");
}

export async function fetchDeliveries(request = apiRequest) {
  return checkedList(await request("/deliveries"), isDelivery, INVALID_DELIVERY_LIST);
}

export async function fetchDrivers(request = apiRequest) {
  return checkedList(await request("/drivers"), isDriver, "The server returned an invalid driver list.");
}

export async function fetchMyDeliveries(request = apiRequest) {
  return checkedList(await request("/drivers/me/deliveries"), isDelivery, INVALID_DELIVERY_LIST);
}

export async function createDelivery(orderId, request = apiRequest) {
  return checkedDelivery(await request(`/orders/${orderId}/deliveries`, { method: "POST" }));
}

export async function assignDriver(deliveryId, driverId, request = apiRequest) {
  return checkedDelivery(await request(`/deliveries/${deliveryId}/driver`,
    { method: "PUT", body: { driver_id: driverId } }));
}

export async function cancelDelivery(deliveryId, request = apiRequest) {
  return checkedDelivery(await request(`/deliveries/${deliveryId}/cancel`, { method: "POST" }));
}

export async function advanceDelivery(deliveryId, status, request = apiRequest) {
  if (!DRIVER_STEPS.includes(status)) throw new ApiError("Unknown delivery step.");
  return checkedDelivery(await request(`/deliveries/${deliveryId}/status`,
    { method: "POST", body: { status } }));
}
