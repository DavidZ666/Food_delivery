import test from "node:test";
import assert from "node:assert/strict";
import { staffLinks } from "../../frontend/js/staff-links.js";

const ORDER_BOARD = { href: "manage-orders.html", label: "Order board" };
const MANAGE_MENU = { href: "manage-menu.html", label: "Manage Menu" };
const DISPATCH = { href: "dispatch.html", label: "Dispatch" };
const MY_DELIVERIES = { href: "my-deliveries.html", label: "My deliveries" };
const REPORTS = { href: "reports.html", label: "Reports" };

test("restaurant owners get the order board and menu management", () => {
  assert.deepEqual(staffLinks("restaurant_owner"), [ORDER_BOARD, MANAGE_MENU]);
});

test("admins get the order board, menu management, dispatch and reports", () => {
  assert.deepEqual(staffLinks("admin"), [ORDER_BOARD, MANAGE_MENU, DISPATCH, REPORTS]);
});

test("drivers get only their deliveries", () => {
  assert.deepEqual(staffLinks("driver"), [MY_DELIVERIES]);
});

test("customers and unknown roles get no staff links", () => {
  for (const role of ["customer", "", null, undefined, "constructor"]) {
    assert.deepEqual(staffLinks(role), [], String(role));
  }
});

test("callers cannot change the shared link list", () => {
  staffLinks("admin")[0].label = "Changed";
  staffLinks("admin").push({ href: "x.html", label: "X" });
  assert.deepEqual(staffLinks("admin"), [ORDER_BOARD, MANAGE_MENU, DISPATCH, REPORTS]);
});
