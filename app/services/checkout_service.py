"""Checkout (#90): atomically save an order snapshot and its cart consumption."""
from math import isfinite
from threading import Lock

from app.core.errors import ConflictError
from app.repositories import cart_repo, order_repo, restaurant_repo
from app.schemas.order import Order, utc_timestamp
from app.services import cart_service, catalog, customer_service
from app.services.order_snapshot import to_public_order


class EmptyCartError(ConflictError):
    pass


# One checkout at a time in this process, so a cart cannot be ordered twice.
_checkout_lock = Lock()


def _current_item(restaurant_id: int, line: dict) -> dict:
    """Re-read the menu item; it must still exist, belong to the cart's restaurant and be available."""
    try:
        product = catalog.get_orderable_item(line["product_id"], restaurant_id)
    except catalog.MenuItemNotFoundError:
        # the item was in the cart, so if it's gone now checkout says unavailable (409), not 404
        raise catalog.MenuItemUnavailableError("Menu item is unavailable") from None
    unit_price = product["price"]
    return {"product_id": product["product_id"], "name": product["name"], "unit_price": unit_price,
            "quantity": line["quantity"], "line_total": round(unit_price * line["quantity"], 2)}


def checkout(customer_id: int) -> Order:
    """Create a placed order from the active cart at current menu prices.

    Item mutations of the same cart wait while checkout holds its cart lock, so
    the order buys exactly the items read. The order and cart consumption receipt
    share one atomic write; a failed write leaves the cart untouched.
    """
    with _checkout_lock, cart_repo.cart_lock(customer_id):
        # A queued checkout must use account state after the preceding checkout.
        customer = customer_service.require_active_customer(customer_id)
        cart = cart_repo.get_by_customer_id(customer_id)
        if cart is None:
            raise cart_service.CartNotFoundError("Cart not found")
        if not cart["items"]:
            raise EmptyCartError("Cart is empty")
        restaurant = restaurant_repo.get_by_id(cart["restaurant_id"])
        # A blank stored name (only possible by hand-editing) cannot become the order's snapshot.
        if restaurant is None or not restaurant["name"].strip():
            raise catalog.MenuItemUnavailableError("Menu item is unavailable")
        items = [_current_item(cart["restaurant_id"], line) for line in cart["items"]]
        subtotal = round(sum(item["line_total"] for item in items), 2)
        if not isfinite(subtotal):
            raise cart_service.CartTotalError("Cart total is too large")
        created_at = utc_timestamp()
        order = order_repo.create({
            "customer_id": customer_id, "restaurant_id": cart["restaurant_id"],
            "restaurant_name": restaurant["name"],
            "delivery_address": customer.delivery_address.model_dump(),
            "items": items, "subtotal": subtotal, "total": subtotal,
            "status": "placed", "created_at": created_at,
            "status_history": [{"status": "placed", "at": created_at}],
            "cart_consumption": {"cart_id": cart["cart_id"],
                                 "generation": cart.get("checkout_generation", 0)},
        })
    return to_public_order(order)
