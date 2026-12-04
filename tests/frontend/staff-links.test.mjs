import test from "node:test";
import assert from "node:assert/strict";
import { staffLinks } from "../../frontend/js/staff-links.js";

const ORDER_BOARD = { href: "manage-orders.html", label: "Order board" };
const REPORTS = { href: "reports.html", label: "Reports" };

test("restaurant owners get the order board", () => {
  assert.deepEqual(staffLinks("restaurant_owner"), [ORDER_BOARD]);
});

test("admins get the order board and reports", () => {
  assert.deepEqual(staffLinks("admin"), [ORDER_BOARD, REPORTS]);
});

test("customers, drivers and unknown roles get no staff links", () => {
  for (const role of ["customer", "driver", "", null, undefined, "constructor"]) {
    assert.deepEqual(staffLinks(role), [], String(role));
  }
});

test("callers cannot change the shared link list", () => {
  staffLinks("admin")[0].label = "Changed";
  staffLinks("admin").push({ href: "x.html", label: "X" });
  assert.deepEqual(staffLinks("admin"), [ORDER_BOARD, REPORTS]);
});
