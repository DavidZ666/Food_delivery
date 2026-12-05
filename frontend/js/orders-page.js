// orders page (#97). lists the signed-in customer's orders, or shows one
// order with ?id=. request and validation logic is in orders.js

import { orderDetails } from "./order-view.js";
import {
  fetchOrder,
  fetchOrders,
  canCustomerCancel,
  cancelOrder,
  money,
  orderIdFrom,
  placedAt,
} from "./orders.js";
import { statusLabel } from "./order-status.js";
import { getCustomer, getToken } from "./session.js";

const main = document.querySelector("#main");
const heading = document.querySelector("#orders-heading");
const status = document.querySelector("#orders-status");
const back = document.querySelector("#orders-back");
const signIn = document.querySelector("#orders-sign-in");
const empty = document.querySelector("#orders-empty");
const list = document.querySelector("#orders-list");
const detail = document.querySelector("#order-detail");

function showStatus(message, isError = false) {
  status.textContent = message;
  status.dataset.kind = isError ? "error" : "info";
}

const restaurantLabel = (order) => order.restaurant_name ?? `Restaurant #${order.restaurant_id}`;

async function showList(customerId) {
  const orders = await fetchOrders(customerId);
  if (!orders.length) {
    empty.hidden = false;
    return;
  }

  // newest first, the API sends them oldest first
  for (const order of [...orders].reverse()) {
    const row = document.createElement("li");
    const title = document.createElement("h2");
    const link = document.createElement("a");
    link.href = `orders.html?id=${order.order_id}`;
    link.textContent = `Order #${order.order_id}`;
    title.append(link);

    const count = order.items.reduce((sum, item) => sum + item.quantity, 0);
    const summary = document.createElement("p");
    summary.textContent = `${restaurantLabel(order)} · ` +
      `${count} ${count === 1 ? "item" : "items"} · ${money(order.total)} · ` +
      `${statusLabel(order.status)} · placed ${placedAt(order.created_at)}`;

    row.append(title, summary);
    list.append(row);
  }
  list.hidden = false;
}

async function showOne(customerId, orderId) {
  back.hidden = false;
  heading.textContent = `Order #${orderId}`;
  document.title = `Order #${orderId} · ByteBites`;

  const order = await fetchOrder(customerId, orderId);
  renderOrder(customerId, order);
}

function renderOrder(customerId, order) {
  detail.replaceChildren(orderDetails(order));
  detail.hidden = false;
  // Other roles can read their own orders, but only customers can cancel here.
  if (getCustomer()?.role !== "customer" || !canCustomerCancel(order)) return;
  const actions = document.createElement("div");
  const cancel = document.createElement("button");
  cancel.type = "button";
  cancel.textContent = "Cancel order";
  const keep = document.createElement("button");
  keep.type = "button";
  keep.textContent = "Keep order";
  keep.hidden = true;
  let confirming = false;
  let busy = false;
  keep.addEventListener("click", () => {
    if (busy) return;
    confirming = false;
    cancel.textContent = "Cancel order";
    keep.hidden = true;
    cancel.focus();
  });
  cancel.addEventListener("click", async () => {
    if (busy) return;
    if (!confirming) {
      confirming = true;
      cancel.textContent = "Confirm cancellation";
      keep.hidden = false;
      return;
    }
    busy = true;
    cancel.disabled = keep.disabled = true;
    showStatus("Cancelling order...");
    try {
      const updated = await cancelOrder(customerId, order.order_id);
      renderOrder(customerId, updated);
      showStatus(`Order #${order.order_id} cancelled.`);
      heading.focus();
    } catch (error) {
      const message = error.message || "Could not cancel the order.";
      showStatus(message, true);
      if (error.status === 401) signIn.hidden = false;
      // Never offer a second cancellation against a stale or uncertain order.
      actions.remove();
      if (error.status !== 401 && error.status !== 403) {
        try {
          await showOne(customerId, order.order_id);
        } catch (refreshError) {
          showStatus(`${message} Could not refresh the order. Reload the page to try again.`, true);
          if (refreshError.status === 401) signIn.hidden = false;
        }
      }
      heading.focus();
    }
  });
  actions.append(cancel, keep);
  detail.append(actions);
}

async function start() {
  const customer = getCustomer();
  if (!getToken() || !customer) {
    signIn.hidden = false;
    return;
  }

  const orderId = orderIdFrom(window.location.search);
  if (orderId === false) {
    back.hidden = false;
    showStatus("Invalid or missing order ID.", true);
    return;
  }

  showStatus(orderId === null ? "Loading your orders..." : "Loading order...");
  main.setAttribute("aria-busy", "true");
  try {
    if (orderId === null) {
      await showList(customer.id);
    } else {
      await showOne(customer.id, orderId);
    }
    showStatus("");
  } catch (error) {
    showStatus(error.message || "Could not load your orders.", true);
    // api.js already dropped the expired session, so offer to sign in again
    if (error.status === 401) signIn.hidden = false;
  } finally {
    main.setAttribute("aria-busy", "false");
  }
}

void start();
