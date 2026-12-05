// builds the DOM for one order (#97). used by the checkout confirmation on
// restaurant.html and by orders.html so an order looks the same in both

import { statusLabel } from "./order-status.js";
import { deliveryText, historyEntries, money, placedAt, restaurantText } from "./orders.js";

// value is text, or an element to put inside the <dd>
function addFact(list, label, value) {
  const term = document.createElement("dt");
  term.textContent = label;
  const description = document.createElement("dd");
  if (typeof value === "string") description.textContent = value;
  else description.append(value);
  list.append(term, description);
}

// one <li> per status change, oldest first: "Preparing — 2026-11-20 23:40 UTC"
function statusHistory(order) {
  const list = document.createElement("ol");
  list.className = "status-history";
  for (const entry of historyEntries(order)) {
    const item = document.createElement("li");
    const time = document.createElement("time");
    time.dateTime = entry.datetime;
    time.textContent = entry.at;
    item.append(`${entry.label} — `, time);
    list.append(item);
  }
  return list;
}

function cell(tag, text, scope) {
  const element = document.createElement(tag);
  element.textContent = text;
  if (scope) element.scope = scope;
  return element;
}

// the restaurant name is the one stored on the order at checkout (#145), so
// renaming the restaurant later never rewrites what an old order shows
export function orderDetails(order, restaurantName = order.restaurant_name ?? null) {
  const wrapper = document.createElement("div");
  wrapper.className = "order";

  const facts = document.createElement("dl");
  const address = order.delivery_address;
  addFact(facts, "Order", `#${order.order_id}`);
  addFact(facts, "Placed", placedAt(order.created_at));
  addFact(facts, "Restaurant", restaurantName ?? restaurantText(order));
  addFact(facts, "Status", statusLabel(order.status));
  addFact(facts, "History", statusHistory(order));
  // delivery only exists once the restaurant has dispatched the order (#150)
  const delivery = deliveryText(order.delivery);
  if (delivery !== null) addFact(facts, "Delivery", delivery);
  addFact(facts, "Deliver to",
    `${address.address}, ${address.city}, ${address.province} ${address.postal_code}`);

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
  wrapper.append(facts, scroller);
  return wrapper;
}
