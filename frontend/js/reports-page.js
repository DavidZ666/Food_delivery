// admin reports page (#158). requests, validation and cell text are in
// reports.js; the backend still answers 403 for anyone but an admin

import { canReadReports, fetchReports, itemRows, revenueRows, statusRows } from "./reports.js";
import { getCustomer, getToken } from "./session.js";

const main = document.querySelector("#main");
const status = document.querySelector("#reports-status");
const signIn = document.querySelector("#reports-sign-in");
const forbidden = document.querySelector("#reports-forbidden");
const reports = document.querySelector("#reports");

function showStatus(message, kind = "info") {
  status.textContent = message;
  status.dataset.kind = message ? kind : "";
}

function cell(tag, text) {
  const element = document.createElement(tag);
  element.textContent = text;
  return element;
}

// first cell names the row; an empty report gets one row with the table's
// own empty text so the caption and headings stay in place
function fill(body, rows) {
  const columns = body.closest("table").querySelectorAll("thead th").length;
  if (!rows.length) {
    const empty = cell("td", body.dataset.empty);
    empty.colSpan = columns;
    empty.className = "report-empty";
    const row = document.createElement("tr");
    row.append(empty);
    body.replaceChildren(row);
    return;
  }
  body.replaceChildren(...rows.map(([name, ...values]) => {
    const row = document.createElement("tr");
    const heading = cell("th", name);
    heading.scope = "row";
    row.append(heading, ...values.map((value) => cell("td", value)));
    return row;
  }));
}

async function start() {
  // no API calls for signed-out visitors
  const customer = getToken() ? getCustomer() : null;
  if (!customer) {
    signIn.hidden = false;
    return;
  }
  if (!canReadReports(customer.role)) {
    forbidden.hidden = false;
    return;
  }

  showStatus("Loading reports...");
  main.setAttribute("aria-busy", "true");
  try {
    const report = await fetchReports();
    fill(document.querySelector("#revenue-rows"), revenueRows(report.revenue));
    fill(document.querySelector("#item-rows"), itemRows(report.items));
    fill(document.querySelector("#status-rows"), statusRows(report.statuses));
    reports.hidden = false;
    showStatus("");
  } catch (error) {
    showStatus(error.message || "Could not load the reports.", "error");
    if (error.status === 401) signIn.hidden = false;
    if (error.status === 403) forbidden.hidden = false;
  } finally {
    main.setAttribute("aria-busy", "false");
  }
}

void start();
