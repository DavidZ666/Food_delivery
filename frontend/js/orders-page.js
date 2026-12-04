// orders page (#97). lists the signed-in customer's orders, or shows one
// order with ?id=. request and validation logic is in orders.js

import { statusLabel } from "./order-status.js";
import { orderDetails } from "./order-view.js";
import {
  canCustomerCancel,
  cancelOrder,
  fetchOrder,
  fetchOrders,
  money,
  orderIdFrom,
  placedAt,
  restaurantText,
} from "./orders.js";
import { getCustomer, getToken } from "./session.js";

const main = document.querySelector("#main");
const heading = document.querySelector("#orders-heading");
const status = document.querySelector("#orders-status");
const back = document.querySelector("#orders-back");
const signIn = document.querySelector("#orders-sign-in");
const empty = document.querySelector("#orders-empty");
const list = document.querySelector("#orders-list");
const detail = document.querySelector("#order-detail");

function showStatus(message, kind = "info") {
  status.textContent = message;
  status.dataset.kind = message ? kind : "";
}

function button(label, className, onClick) {
  const element = document.createElement("button");
  element.type = "button";
  element.textContent = label;
  if (className) element.className = className;
  element.addEventListener("click", onClick);
  return element;
}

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
    summary.textContent = `${statusLabel(order.status)} · ${restaurantText(order)} · ` +
      `${count} ${count === 1 ? "item" : "items"} · ${money(order.total)} · ` +
      `placed ${placedAt(order.created_at)}`;

    row.append(title, summary);
    list.append(row);
  }
  list.hidden = false;
}

// cancel takes two steps: "Cancel order", then "Confirm cancellation" or
// "Keep order". the buttons only show when the API rules allow it (#144)
function renderActions(actions, customerId, order) {
  if (!canCustomerCancel(order)) {
    actions.replaceChildren();
    actions.hidden = true;
    return;
  }

  const cancel = button("Cancel order", "button-danger", () => {
    const confirm = button("Confirm cancellation", "button-danger",
      () => void confirmCancel(actions, customerId, order));
    const keep = button("Keep order", "button-quiet", () => {
      renderActions(actions, customerId, order);
      actions.querySelector("button")?.focus();
    });
    actions.replaceChildren(confirm, keep);
    // the safe choice gets focus first
    keep.focus();
  });
  actions.replaceChildren(cancel);
  actions.hidden = false;
}

function renderOrder(customerId, order) {
  const actions = document.createElement("p");
  actions.className = "actions";
  actions.id = "order-actions";
  detail.replaceChildren(orderDetails(order), actions);
  renderActions(actions, customerId, order);
  detail.hidden = false;
}

async function confirmCancel(actions, customerId, order) {
  const label = `Order #${order.order_id}`;
  for (const control of actions.querySelectorAll("button")) control.disabled = true;
  main.setAttribute("aria-busy", "true");
  try {
    const cancelled = await cancelOrder(customerId, order.order_id);
    renderOrder(customerId, cancelled);
    showStatus(`${label} cancelled.`, "success");
  } catch (error) {
    showStatus(error.message || "Could not cancel the order.", "error");
    if (error.status === 401) {
      // api.js already dropped the expired session
      detail.hidden = true;
      signIn.hidden = false;
    } else if (error.status === 404 || error.status === 403) {
      detail.hidden = true;
    } else if (error.status === 409) {
      // the order moved on since this page loaded: show what the backend has now
      await refresh(customerId, order);
    } else {
      // network or server error: nothing changed, so let them try again
      renderActions(actions, customerId, order);
    }
  } finally {
    main.setAttribute("aria-busy", "false");
    // the buttons were replaced, so keep focus on the page
    heading.focus();
  }
}

async function refresh(customerId, order) {
  try {
    renderOrder(customerId, await fetchOrder(customerId, order.order_id));
  } catch (error) {
    // keep the 409 message and say the reload failed too
    showStatus(`${status.textContent} ${error.message || "Could not reload the order."}`, "error");
    detail.hidden = true;
    if (error.status === 401) signIn.hidden = false;
  }
}

async function showOne(customerId, orderId) {
  back.hidden = false;
  heading.textContent = `Order #${orderId}`;
  document.title = `Order #${orderId} · ByteBites`;
  renderOrder(customerId, await fetchOrder(customerId, orderId));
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
    showStatus("Invalid or missing order ID.", "error");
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
    showStatus(error.message || "Could not load your orders.", "error");
    // api.js already dropped the expired session, so offer to sign in again
    if (error.status === 401) signIn.hidden = false;
  } finally {
    main.setAttribute("aria-busy", "false");
  }
}

void start();
