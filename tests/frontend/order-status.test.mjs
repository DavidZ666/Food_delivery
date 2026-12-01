import assert from "node:assert/strict";
import { test } from "node:test";

import { ORDER_STATUSES, STATUS_LABELS, isTerminalStatus, statusLabel } from "../../frontend/js/order-status.js";

const expectedStatuses = [
  ["placed", "Placed", false],
  ["preparing", "Preparing", false],
  ["ready_for_pickup", "Ready for pickup", false],
  ["out_for_delivery", "Out for delivery", false],
  ["delivered", "Delivered", true],
  ["cancelled", "Cancelled", true],
];

test("exports order statuses in workflow order with their display labels", () => {
  assert.deepEqual(ORDER_STATUSES, expectedStatuses.map(([status]) => status));
  assert.deepEqual(STATUS_LABELS, Object.fromEntries(expectedStatuses.map(([status, label]) => [status, label])));
});

for (const [status, label, terminal] of expectedStatuses) {
  test(`returns the display label and terminal state for ${status}`, () => {
    assert.equal(statusLabel(status), label);
    assert.equal(isTerminalStatus(status), terminal);
  });
}

test("returns unknown statuses unchanged and keeps them nonterminal", () => {
  for (const status of ["awaiting_pickup", "constructor", "__proto__"]) {
    assert.equal(statusLabel(status), status);
    assert.equal(isTerminalStatus(status), false);
  }
});
