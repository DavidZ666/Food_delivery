// DOM pieces shared by the dispatch page and the driver page (#154). the
// rules and requests are in deliveries.js

import { addressText, deliveryLabel, deliveryRestaurant } from "./deliveries.js";

export function button(label, className, onClick) {
  const element = document.createElement("button");
  element.type = "button";
  element.textContent = label;
  if (className) element.className = className;
  element.addEventListener("click", onClick);
  return element;
}

export function line(text, className = "") {
  const element = document.createElement("p");
  element.textContent = text;
  if (className) element.className = className;
  return element;
}

// one list item with a focusable heading; key lets the page find the card
// again after a reload
export function card(key, heading) {
  const item = document.createElement("li");
  item.className = "order-card";
  item.dataset.key = key;
  const title = document.createElement("h3");
  title.textContent = heading;
  title.tabIndex = -1;
  item.append(title);
  return item;
}

export const deliveryKey = (delivery) => `delivery-${delivery.delivery_id}`;

// heading, status, restaurant, address and driver for one delivery
export function deliveryCard(delivery) {
  const item = card(deliveryKey(delivery), `Delivery #${delivery.delivery_id} · Order #${delivery.order_id}`);
  item.append(
    line(`Status: ${deliveryLabel(delivery.status)}`, "delivery-state"),
    line(deliveryRestaurant(delivery)),
    line(`Deliver to ${addressText(delivery.delivery_address)}`),
  );
  if (delivery.driver_name) item.append(line(`Driver: ${delivery.driver_name}`));
  return item;
}

// after a reload, focus the card with this key (it may have moved to another
// list) or fall back to the given element
export function focusCard(key, fallback) {
  const heading = key ? document.querySelector(`[data-key="${key}"] h3`) : null;
  (heading ?? fallback)?.focus();
}
