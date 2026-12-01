export const ORDER_STATUSES = [
  "placed",
  "preparing",
  "ready_for_pickup",
  "out_for_delivery",
  "delivered",
  "cancelled",
];

export const STATUS_LABELS = {
  placed: "Placed",
  preparing: "Preparing",
  ready_for_pickup: "Ready for pickup",
  out_for_delivery: "Out for delivery",
  delivered: "Delivered",
  cancelled: "Cancelled",
};

export const statusLabel = (status) => Object.hasOwn(STATUS_LABELS, status) ? STATUS_LABELS[status] : status;
export const isTerminalStatus = (status) => status === "delivered" || status === "cancelled";
