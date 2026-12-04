// driver deliveries page (#154). request and rule helpers are in
// deliveries.js; the backend still checks that the delivery is assigned to
// this driver and that the step is allowed

import {
  advanceDelivery,
  canDriveDeliveries,
  deliveryLabel,
  driverAction,
  fetchMyDeliveries,
  splitByActive,
} from "./deliveries.js";
import { button, deliveryCard, focusCard } from "./delivery-cards.js";
import { getCustomer, getToken } from "./session.js";

const main = document.querySelector("#main");
const status = document.querySelector("#driver-status");
const signIn = document.querySelector("#driver-sign-in");
const forbidden = document.querySelector("#driver-forbidden");
const page = document.querySelector("#driver-deliveries");
const currentHeading = document.querySelector("#current-heading");
const currentEmpty = document.querySelector("#current-empty");
const currentList = document.querySelector("#current-list");
const completedEmpty = document.querySelector("#completed-empty");
const completedList = document.querySelector("#completed-list");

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

// runs one step, announces the outcome, then reloads so the button matches
// what the backend now has (also after a 409 from a stale card)
async function runAction(item, label, action, success) {
  for (const control of item.querySelectorAll("button")) control.disabled = true;
  try {
    const result = await action();
    showStatus(success(result), "success");
  } catch (error) {
    // a 403 here usually means the delivery was reassigned to someone else;
    // the account itself may still be fine, so reload instead of hiding the
    // page (the reload shows the sign-in or forbidden message if it is not)
    const message = error.status === 403 ? `You can no longer update ${label}.` : error.message;
    showStatus(message || "Could not update the delivery.", "error");
    if (error.status === 401) {
      showRejected(error);
      return;
    }
  }
  await load({ announce: false });
  // the card moves to Past deliveries once delivered
  focusCard(item.dataset.key, currentHeading);
}

function renderDelivery(delivery) {
  const item = deliveryCard(delivery);
  const next = driverAction(delivery);
  if (next) {
    const actions = document.createElement("p");
    actions.className = "actions";
    const label = `Delivery #${delivery.delivery_id}`;
    actions.append(button(next.label, "", () => runAction(item, label,
      () => advanceDelivery(delivery.delivery_id, next.status),
      (updated) => `${label} is now ${deliveryLabel(updated.status).toLowerCase()}.`)));
    item.append(actions);
  }
  return item;
}

async function load({ announce = true } = {}) {
  const id = ++loadId;
  if (announce) showStatus("Loading your deliveries...");
  main.setAttribute("aria-busy", "true");
  try {
    const { active, completed } = splitByActive(await fetchMyDeliveries());
    if (id !== loadId) return;
    currentList.replaceChildren(...active.map(renderDelivery));
    completedList.replaceChildren(...completed.map(renderDelivery));
    currentEmpty.hidden = active.length > 0;
    completedEmpty.hidden = completed.length > 0;
    if (announce) {
      showStatus(`${active.length} active ${active.length === 1 ? "delivery" : "deliveries"}.`);
    }
  } catch (error) {
    if (id !== loadId) return;
    // drop the old cards so their buttons never act on lists we could not load
    currentList.replaceChildren();
    completedList.replaceChildren();
    currentEmpty.hidden = true;
    completedEmpty.hidden = true;
    showStatus(error.message || "Could not load your deliveries.", "error");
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
  if (!canDriveDeliveries(customer.role)) {
    forbidden.hidden = false;
    return;
  }
  page.hidden = false;
  void load();
}

start();
