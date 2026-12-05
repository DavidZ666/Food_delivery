// builds the DOM for one order (#97). used by the checkout confirmation on
// restaurant.html and by orders.html so an order looks the same in both

import { historyEntries, money, placedAt } from "./orders.js";
import { statusLabel } from "./order-status.js";

const DELIVERY_LABELS = {
  pending: "Awaiting driver", assigned: "Driver assigned", picked_up: "Picked up",
  delivered: "Delivered", cancelled: "Delivery cancelled",
};

function addFact(list, label, value) {
  const term = document.createElement("dt");
  term.textContent = label;
  const description = document.createElement("dd");
  description.textContent = value;
  list.append(term, description);
}

function cell(tag, text, scope) {
  const element = document.createElement(tag);
  element.textContent = text;
  if (scope) element.scope = scope;
  return element;
}

export function orderDetails(order, restaurantName = order.restaurant_name ?? null) {
  const wrapper = document.createElement("div");
  wrapper.className = "order";

  const facts = document.createElement("dl");
  const address = order.delivery_address;
  addFact(facts, "Order", `#${order.order_id}`);
  addFact(facts, "Placed", placedAt(order.created_at));
  addFact(facts, "Restaurant", restaurantName ?? `Restaurant #${order.restaurant_id}`);
  addFact(facts, "Status", statusLabel(order.status));
  addFact(facts, "Deliver to",
    `${address.address}, ${address.city}, ${address.province} ${address.postal_code}`);

  if (order.delivery) {
    const delivery = order.delivery;
    const label = Object.hasOwn(DELIVERY_LABELS, delivery.status)
      ? DELIVERY_LABELS[delivery.status] : delivery.status;
    addFact(facts, "Delivery", label + (delivery.driver_name ? ` — ${delivery.driver_name}` : ""));
  }
  const historyHeading = document.createElement("h2");
  historyHeading.textContent = "Status history";
  const history = document.createElement("ol");
  history.className = "status-history";
  history.setAttribute("aria-label", "Status history");
  for (const entry of historyEntries(order)) {
    const item = document.createElement("li");
    item.textContent = `${entry.label} — ${entry.at}`;
    history.append(item);
  }

  // the table can scroll sideways on its own so the page never does
  const scroller = document.createElement("div");
  scroller.className = "table-scroll";
  const table = document.createElement("table");
  table.append(cell("caption", "Items"));

  const head = document.createElement("thead");
  const headings = document.createElement("tr");
  for (const label of ["Item", "Price", "Quantity", "Line total"]) headings.append(cell("th", label, "col"));
  head.append(headings);

  const body = document.createElement("tbody");
  for (const item of order.items) {
    const row = document.createElement("tr");
    row.append(
      cell("th", item.name, "row"),
      cell("td", money(item.unit_price)),
      cell("td", String(item.quantity)),
      cell("td", money(item.line_total)),
    );
    body.append(row);
  }

  // subtotal and total are the ones the backend saved, never added up here
  const foot = document.createElement("tfoot");
  for (const [label, amount] of [["Subtotal", order.subtotal], ["Total", order.total]]) {
    const row = document.createElement("tr");
    const name = cell("th", label, "row");
    name.colSpan = 3;
    row.append(name, cell("td", money(amount)));
    foot.append(row);
  }

  table.append(head, body, foot);
  scroller.append(table);
  wrapper.append(facts, historyHeading, history, scroller);
  return wrapper;
}
