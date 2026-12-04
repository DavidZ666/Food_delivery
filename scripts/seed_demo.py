"""Build the demonstration data set (#171): python -m scripts.seed_demo [--output DIR] [--force]

Every record is created through the application's services and repositories, so
the output passes the same strict storage validation as the running app:
passwords are hashed by app.core.customer_auth, orders come from real checkouts
and move through the lifecycle and delivery services.

The output folder is reset to empty collections first. It refuses to replace a
non-empty customers.json or orders.json unless --force is given. Password hashes
and timestamps differ on every run; the IDs, names, prices and statuses do not.
"""
import argparse
import json
import os
import sys
from pathlib import Path

from app.core.config import PROJECT_ROOT
from app.repositories import customer_repo
from app.schemas.cart import CartItemAdd
from app.schemas.customer import CustomerCreate
from app.schemas.restaurant import RestaurantCreate
from app.services import (
    cart_service, checkout_service, customer_service, delivery_service, menu_service,
    order_service, restaurant_service,
)


# Demo-only credentials, published in README. Never reuse them for a real account.
DEMO_PASSWORD = "bytebites-demo"
COLLECTIONS = ("restaurants.json", "products.json", "customers.json", "carts.json", "orders.json")
PROTECTED = ("customers.json", "orders.json")

KELOWNA = {"city": "Kelowna", "province": "BC", "postal_code": "V1V 1V1"}

# The first two restaurants and their four items keep the IDs, names and prices
# that were committed before #171, so existing links and documentation stay valid.
RESTAURANTS = [
    ({
        "name": "McDonalds", "cuisine": "Fast Food",
        "description": "Fast food restaurant serving burgers, fries, and more.",
        "logo_url": "https://www.svgrepo.com/show/303106/mcdonald-s-15-logo.svg",
        "location": {"address": "123 Street St", **KELOWNA},
        "hours": {"monday": "07:00-23:00", "tuesday": "07:00-23:00", "wednesday": "07:00-23:00",
                  "thursday": "07:00-23:00", "friday": "07:00-00:00", "saturday": "07:00-00:00",
                  "sunday": "07:00-23:00"},
    }, [
        {"name": "Big Mac",
         "description": "Two beef patties with lettuce, cheese, pickles, onions and sauce.",
         "price": 6.99, "category": "Burgers",
         "image": "https://tse3.mm.bing.net/th/id/OIP.UNs1gey1liZibpFjEpL-jwHaFA?r=0&rs=1&pid=ImgDetMain&o=7&rm=3",
         "is_available": True},
        {"name": "Medium Fries", "description": "Crispy golden fries.", "price": 3.49, "category": "Sides",
         "image": "https://tse1.mm.bing.net/th/id/OIP.ybvvUHbZO8IoVZyTzKWahAHaHa?r=0&rs=1&pid=ImgDetMain&o=7&rm=3",
         "is_available": True},
    ]),
    ({
        "name": "KFC", "cuisine": "Fried Chicken",
        "description": "Finger Lickin' good fried chicken and sides.",
        "logo_url": "https://pngimg.com/uploads/kfc/kfc_PNG33.png",
        "location": {"address": "1 Street St", **KELOWNA},
        "hours": {day: "07:00-22:00" for day in (
            "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")},
    }, [
        {"name": "Fried Chicken Bucket", "description": "Golden and crispy fried chicken pieces.",
         "price": 12.99, "category": "Main Dishes",
         "image": "https://images.ctfassets.net/wtodlh47qxpt/2YPzMN8EFsAnx6VS2waX18/29e106d4f989f718ce0041dd54e02834/D-K009-prod",
         "is_available": True},
        {"name": "Macaroni Salad", "description": "A delicious salad with macaroni and dressing.",
         "price": 3.49, "category": "Sides",
         "image": "https://thecaglediaries.com/wp-content/uploads/2023/06/KFC-Macaroni-Salad-Recipe-Hero-2-1024x1536.jpg",
         "is_available": True},
    ]),
    ({
        "name": "Lakeside Pizza Co.", "cuisine": "Pizza",
        "description": "Wood-fired pizzas and sides made to order.",
        "location": {"address": "450 Lakeshore Rd", **KELOWNA},
        "hours": {"monday": None, "tuesday": "11:00-22:00", "wednesday": "11:00-22:00",
                  "thursday": "11:00-22:00", "friday": "11:00-23:00", "saturday": "11:00-23:00",
                  "sunday": "12:00-21:00"},
    }, [
        {"name": "Margherita Pizza", "description": "Tomato, fresh mozzarella and basil.",
         "price": 14.99, "category": "Pizza"},
        {"name": "Pepperoni Pizza", "description": "Tomato, mozzarella and pepperoni.",
         "price": 16.49, "category": "Pizza"},
        {"name": "Garlic Knots", "description": "Six knots brushed with garlic butter.",
         "price": 5.99, "category": "Sides"},
        # Unavailable from the start, for the availability exception scenario.
        {"name": "Truffle Mushroom Pizza", "description": "Seasonal; currently sold out.",
         "price": 21.99, "category": "Pizza", "is_available": False},
    ]),
]

# (email, role, name, phone, street address). Every account uses DEMO_PASSWORD.
ACCOUNTS = [
    ("customer@bytebites.demo", "customer", "Casey Customer", "250-555-0101", "10 Orchard Way"),
    ("customer2@bytebites.demo", "customer", "Jordan Repeat", "250-555-0102", "22 Vineyard Ave"),
    ("owner@bytebites.demo", "restaurant_owner", "Olivia Owner", "250-555-0103", "35 Harvey Ave"),
    ("admin@bytebites.demo", "admin", "Avery Admin", "250-555-0104", "48 Bernard Ave"),
    ("driver@bytebites.demo", "driver", "Dana Driver", "250-555-0105", "57 Ellis St"),
    ("driver2@bytebites.demo", "driver", "Drew Driver", "250-555-0106", "66 Pandosy St"),
]

# Orders for customer2, one per demonstrated status, as (product_id, quantity) lines.
ORDERS = [
    ("delivered", [(1, 2), (2, 1)]),
    ("cancelled", [(3, 1)]),
    ("preparing", [(5, 1), (7, 2)]),
    ("ready_for_pickup", [(3, 1), (4, 2)]),
    ("placed", [(6, 1)]),
]


class OutputNotEmptyError(Exception):
    pass


def _has_records(path: Path) -> bool:
    if not path.exists():
        return False
    try:
        return json.loads(path.read_text(encoding="utf-8")) != []
    except json.JSONDecodeError:
        return True


def _reset(output: Path, force: bool) -> None:
    occupied = [name for name in PROTECTED if _has_records(output / name)]
    if occupied and not force:
        raise OutputNotEmptyError(
            f"{', '.join(occupied)} in {output} already contain records; use --force to replace them.")
    output.mkdir(parents=True, exist_ok=True)
    for name in COLLECTIONS:
        (output / name).write_text("[]\n", encoding="utf-8")
    # A stale high-water mark would shift the product IDs; start the sequence over.
    (output / "product_ids.json").write_text('{\n  "last_product_id": 0\n}\n', encoding="utf-8")


def _seed_catalog() -> None:
    for restaurant, items in RESTAURANTS:
        created = restaurant_service.create_restaurant(RestaurantCreate.model_validate(restaurant))
        for item in items:
            menu_service.create_menu_item(created.id, item)


def _seed_accounts() -> dict[str, int]:
    ids = {}
    for email, role, name, phone, address in ACCOUNTS:
        account = customer_service.register_customer(CustomerCreate(
            name=name, email=email, password=DEMO_PASSWORD, phone=phone,
            delivery_address={"address": address, **KELOWNA},
        ))
        if role != "customer":
            customer_repo.set_role(email, role)
        ids[email] = account.id
    return ids


def _checkout(customer_id: int, lines: list[tuple[int, int]]) -> int:
    cart_service.get_or_create_cart(customer_id)
    for product_id, quantity in lines:
        cart_service.add_item(customer_id, CartItemAdd(product_id=product_id, quantity=quantity))
    return checkout_service.checkout(customer_id).order_id


def _fulfil(order_id: int, driver_id: int) -> None:
    """Run the full management and delivery flow: placed -> ... -> delivered."""
    order_service.advance_order(order_id, "preparing")
    order_service.advance_order(order_id, "ready_for_pickup")
    delivery = delivery_service.create_delivery(order_id)
    delivery_service.assign_driver(delivery.delivery_id, driver_id)
    driver = customer_service.get_customer(driver_id)
    delivery_service.advance_delivery(delivery.delivery_id, "picked_up", driver)
    delivery_service.advance_delivery(delivery.delivery_id, "delivered", driver)


def _seed_orders(accounts: dict[str, int]) -> None:
    customer_id = accounts["customer2@bytebites.demo"]
    for status, lines in ORDERS:
        order_id = _checkout(customer_id, lines)
        if status == "delivered":
            _fulfil(order_id, accounts["driver@bytebites.demo"])
        elif status == "cancelled":
            order_service.cancel_order_for_customer(customer_id, order_id)
        elif status == "preparing":
            order_service.advance_order(order_id, "preparing")
        elif status == "ready_for_pickup":
            order_service.advance_order(order_id, "preparing")
            order_service.advance_order(order_id, "ready_for_pickup")
    # Persist the consumed cart as empty so carts.json matches what the app shows.
    cart_service.clear_cart(customer_id)


def seed(output: Path, force: bool = False) -> None:
    """Write the demo data set into output through the application's services."""
    _reset(output, force)
    previous = os.environ.get("FOOD_DELIVERY_DATA_DIR")
    os.environ["FOOD_DELIVERY_DATA_DIR"] = str(output)
    try:
        _seed_catalog()
        _seed_orders(_seed_accounts())
    finally:
        if previous is None:
            os.environ.pop("FOOD_DELIVERY_DATA_DIR", None)
        else:
            os.environ["FOOD_DELIVERY_DATA_DIR"] = previous


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write the ByteBites demonstration data set.")
    parser.add_argument("--output", type=Path, default=PROJECT_ROOT / "data",
                        help="data folder to write (default: the repository's data/)")
    parser.add_argument("--force", action="store_true",
                        help="replace existing accounts and orders in the output folder")
    args = parser.parse_args(argv)
    try:
        seed(args.output, args.force)
    except OutputNotEmptyError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"Wrote demo data to {args.output}. Every demo account uses the password {DEMO_PASSWORD!r}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
