// management order board page (#142). request and rule helpers are in
// order-board.js; the backend still checks every role and transition

import {
  advanceOrder,
  canManageOrders,
  canManagementCancel,
  cancelAsManagement,
  fetchBoard,
  itemSummary,
  nextManagementAction,
  restaurantText,
} from "./order-board.js";
import { statusLabel } from "./order-status.js";
import { money, placedAt } from "./orders.js";
import { getCustomer, getToken } from "./session.js";

const main = document.querySelector("#main");
const status = document.querySelector("#board-status");
const signIn = document.querySelector("#board-sign-in");
const forbidden = document.querySelector("#board-forbidden");
const board = document.querySelector("#board");
const filter = document.querySelector("#board-filter");
const empty = document.querySelector("#board-empty");
const list = document.querySelector("#board-list");

// only the newest load may draw the list
let loadId = 0;

function showStatus(message, kind = "info") {
  status.textContent = message;
  status.dataset.kind = message ? kind : "";
}

// the API turned this session away: hide the board and say why
function showRejected(error) {
  board.hidden = true;
  if (error.status === 401) signIn.hidden = false;
  if (error.status === 403) forbidden.hidden = false;
}

function button(label, className, onClick) {
  const element = document.createElement("button");
  element.type = "button";
  element.textContent = label;
  if (className) element.className = className;
  element.addEventListener("click", onClick);
  return element;
}

function line(text) {
  const element = document.createElement("p");
  element.textContent = text;
  return element;
}

// runs one action, announces the outcome, then reloads so the buttons match
// what the backend now has (also after a 409 from a stale card)
async function runAction(card, action, success) {
  for (const control of card.querySelectorAll("button")) control.disabled = true;
  try {
    await action();
    showStatus(success, "success");
  } catch (error) {
    showStatus(error.message || "Could not update the order.", "error");
    if (error.status === 401 || error.status === 403) {
      showRejected(error);
      return;
    }
  }
  await load({ announce: false });
  // the card was redrawn, so put focus back on it (or on the filter if the
  // order no longer matches it)
  const heading = list.querySelector(`[data-order-id="${card.dataset.orderId}"] h2`);
  (heading ?? filter).focus();
}

function renderActions(card, actions, order) {
  const label = `Order #${order.order_id}`;
  const controls = [];

  const next = nextManagementAction(order);
  if (next) {
    controls.push(button(next.label, "", () => runAction(card,
      () => advanceOrder(order.order_id, next.status),
      `${label} is now ${statusLabel(next.status)}.`)));
  }

  if (canManagementCancel(order)) {
    const cancel = button("Cancel order", "button-danger", () => {
      // second step instead of window.confirm
      const confirmCancel = button("Confirm cancel", "button-danger", () => runAction(card,
        () => cancelAsManagement(order.order_id), `${label} was cancelled.`));
      const keep = button("Keep order", "button-quiet", () => {
        renderActions(card, actions, order);
        actions.querySelector(".button-danger")?.focus();
      });
      actions.replaceChildren(confirmCancel, keep);
      keep.focus();
    });
    controls.push(cancel);
  }

  actions.replaceChildren(...controls);
  actions.hidden = controls.length === 0;
}

function renderOrder(order) {
  const card = document.createElement("li");
  card.className = "order-card";
  card.dataset.orderId = String(order.order_id);

  const title = document.createElement("h2");
  title.textContent = `Order #${order.order_id}`;
  title.tabIndex = -1;

  const state = document.createElement("p");
  state.className = "board-state";
  state.textContent = `Status: ${statusLabel(order.status)}`;

  const actions = document.createElement("p");
  actions.className = "actions";
  card.append(
    title,
    state,
    line(`${restaurantText(order)} · placed ${placedAt(order.created_at)}`),
    line(itemSummary(order)),
    line(`Total ${money(order.total)}`),
    actions,
  );
  renderActions(card, actions, order);
  return card;
}

async function load({ announce = true } = {}) {
  const id = ++loadId;
  const choice = filter.value;
  if (announce) showStatus("Loading orders...");
  main.setAttribute("aria-busy", "true");
  try {
    const orders = await fetchBoard(choice);
    if (id !== loadId) return;
    list.replaceChildren(...orders.map(renderOrder));
    empty.hidden = orders.length > 0;
    if (announce) {
      showStatus(`${orders.length} ${orders.length === 1 ? "order" : "orders"}` +
        `${choice ? ` ${statusLabel(choice).toLowerCase()}` : ""}.`);
    }
  } catch (error) {
    if (id !== loadId) return;
    // drop the old cards so their buttons never act on a list we could not load
    list.replaceChildren();
    empty.hidden = true;
    showStatus(error.message || "Could not load the orders.", "error");
    showRejected(error);
  } finally {
    if (id === loadId) main.setAttribute("aria-busy", "false");
  }
}

function start() {
  // no API calls for signed-out visitors
  const customer = getToken() ? getCustomer() : null;
  if (!customer) {
    signIn.hidden = false;
    return;
  }
  if (!canManageOrders(customer.role)) {
    forbidden.hidden = false;
    return;
  }
  board.hidden = false;
  filter.addEventListener("change", () => void load());
  void load();
}

start();
