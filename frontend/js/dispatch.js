// admin dispatch page (#154). request and rule helpers are in deliveries.js;
// the backend still checks every role and delivery step

import {
  addressText,
  assignDriver,
  canDispatch,
  cancelDelivery,
  createDelivery,
  dispatchActions,
  fetchDeliveries,
  fetchDrivers,
  fetchReadyOrders,
  isActiveDelivery,
  needsDelivery,
} from "./deliveries.js";
import { button, card, deliveryCard, deliveryKey, focusCard, line } from "./delivery-cards.js";
import { restaurantText } from "./order-board.js";
import { statusLabel } from "./order-status.js";
import { getCustomer, getToken } from "./session.js";

const main = document.querySelector("#main");
const status = document.querySelector("#dispatch-status");
const signIn = document.querySelector("#dispatch-sign-in");
const forbidden = document.querySelector("#dispatch-forbidden");
const page = document.querySelector("#dispatch");
const readyEmpty = document.querySelector("#ready-empty");
const readyList = document.querySelector("#ready-list");
const activeEmpty = document.querySelector("#active-empty");
const activeList = document.querySelector("#active-list");
const noDrivers = document.querySelector("#no-drivers");

// only the newest load may draw the lists
let loadId = 0;

function showStatus(message, kind = "info") {
  status.textContent = message;
  status.dataset.kind = message ? kind : "";
}

// the API turned this session away: hide the lists and say why
function showRejected(error) {
  page.hidden = true;
  if (error.status === 401) signIn.hidden = false;
  if (error.status === 403) forbidden.hidden = false;
}

// runs one action, announces the outcome, then reloads so the lists and
// buttons match what the backend now has (also after a 409 from a stale card).
// success and nextFocus get the action's result
async function runAction(item, action, success, nextFocus = () => item.dataset.key) {
  const fallback = item.closest("section")?.querySelector("h2");
  for (const control of item.querySelectorAll("button, select")) control.disabled = true;
  let focusKey = item.dataset.key;
  try {
    const result = await action();
    showStatus(success(result), "success");
    focusKey = nextFocus(result);
  } catch (error) {
    showStatus(error.message || "Could not update the delivery.", "error");
    if (error.status === 401 || error.status === 403) {
      showRejected(error);
      return;
    }
  }
  await load({ announce: false });
  focusCard(focusKey, fallback);
}

function renderReadyOrder(order) {
  const label = `Order #${order.order_id}`;
  const item = card(`order-${order.order_id}`, label);
  item.append(
    line(`Status: ${statusLabel(order.status)}`, "delivery-state"),
    line(restaurantText(order)),
    line(`Deliver to ${addressText(order.delivery_address)}`),
  );
  if (order.delivery?.status === "cancelled") {
    item.append(line(`Delivery #${order.delivery.delivery_id} was cancelled.`));
  }
  const actions = document.createElement("p");
  actions.className = "actions";
  actions.append(button("Create delivery", "", () => runAction(item,
    () => createDelivery(order.order_id),
    (delivery) => `Delivery #${delivery.delivery_id} created for ${label}.`,
    deliveryKey)));
  item.append(actions);
  return item;
}

function driverPicker(delivery, drivers, chosen) {
  const label = document.createElement("label");
  label.className = "delivery-driver";
  const select = document.createElement("select");
  const placeholder = document.createElement("option");
  placeholder.value = "";
  placeholder.textContent = drivers.length ? "Choose a driver" : "No active drivers";
  select.append(placeholder, ...drivers.map((driver) => {
    const option = document.createElement("option");
    option.value = String(driver.id);
    option.textContent = `${driver.name} (${driver.phone})`;
    return option;
  }));
  // keep the current driver selected; a driver who is no longer active is
  // not in the list, so the placeholder shows instead
  if (drivers.some((driver) => driver.id === delivery.driver_id)) select.value = String(delivery.driver_id);
  // an unsaved choice survives "Keep delivery"
  if (chosen && drivers.some((driver) => String(driver.id) === chosen)) select.value = chosen;
  select.disabled = drivers.length === 0;
  label.append("Driver ", select);
  return { label, select };
}

function renderActions(item, actions, delivery, drivers, chosen = "") {
  const label = `Delivery #${delivery.delivery_id}`;
  const allowed = dispatchActions(delivery);
  const controls = [];

  if (allowed.includes("assign")) {
    const { label: picker, select } = driverPicker(delivery, drivers, chosen);
    const assign = button(delivery.status === "assigned" ? "Reassign" : "Assign", "", () => {
      if (!select.value) {
        showStatus("Choose a driver first.", "error");
        select.focus();
        return;
      }
      if (Number(select.value) === delivery.driver_id) {
        showStatus(`${label} is already assigned to ${delivery.driver_name}. Choose another driver.`, "error");
        select.focus();
        return;
      }
      void runAction(item, () => assignDriver(delivery.delivery_id, Number(select.value)),
        (updated) => `${label} assigned to ${updated.driver_name}.`);
    });
    assign.disabled = drivers.length === 0;
    controls.push(picker, assign);
  }

  if (allowed.includes("cancel")) {
    controls.push(button("Cancel delivery", "button-danger", () => {
      const chosenDriver = actions.querySelector("select")?.value ?? "";
      // second step instead of window.confirm
      const confirmCancel = button("Confirm cancel", "button-danger", () => runAction(item,
        () => cancelDelivery(delivery.delivery_id),
        () => `${label} was cancelled. Order #${delivery.order_id} is ready for a new delivery.`,
        () => `order-${delivery.order_id}`));
      const keep = button("Keep delivery", "button-quiet", () => {
        renderActions(item, actions, delivery, drivers, chosenDriver);
        actions.querySelector(".button-danger")?.focus();
      });
      actions.replaceChildren(confirmCancel, keep);
      keep.focus();
    }));
  }

  actions.replaceChildren(...controls);
  actions.hidden = controls.length === 0;
}

function renderDelivery(delivery, drivers) {
  const item = deliveryCard(delivery);
  const actions = document.createElement("div");
  actions.className = "actions";
  item.append(actions);
  renderActions(item, actions, delivery, drivers);
  return item;
}

async function load({ announce = true } = {}) {
  const id = ++loadId;
  if (announce) showStatus("Loading deliveries...");
  main.setAttribute("aria-busy", "true");
  try {
    const [orders, deliveries, drivers] = await Promise.all([
      fetchReadyOrders(), fetchDeliveries(), fetchDrivers(),
    ]);
    if (id !== loadId) return;
    const ready = orders.filter(needsDelivery);
    const active = deliveries.filter(isActiveDelivery);
    readyList.replaceChildren(...ready.map(renderReadyOrder));
    activeList.replaceChildren(...active.map((delivery) => renderDelivery(delivery, drivers)));
    readyEmpty.hidden = ready.length > 0;
    activeEmpty.hidden = active.length > 0;
    noDrivers.hidden = drivers.length > 0;
    if (announce) {
      showStatus(`${ready.length} ${ready.length === 1 ? "order needs" : "orders need"} a delivery, ` +
        `${active.length} active ${active.length === 1 ? "delivery" : "deliveries"}.`);
    }
  } catch (error) {
    if (id !== loadId) return;
    // drop the old cards so their buttons never act on lists we could not load
    readyList.replaceChildren();
    activeList.replaceChildren();
    readyEmpty.hidden = true;
    activeEmpty.hidden = true;
    noDrivers.hidden = true;
    showStatus(error.message || "Could not load the deliveries.", "error");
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
  if (!canDispatch(customer.role)) {
    forbidden.hidden = false;
    return;
  }
  page.hidden = false;
  void load();
}

start();
