from app.core.errors import NotFoundError
from app.repositories import product_repo, restaurant_repo


class RestaurantNotFound(NotFoundError):
    pass


class MenuItemNotFound(NotFoundError):
    pass


def _validate_restaurant(restaurant_id: int):
    restaurant = restaurant_repo.get_by_id(restaurant_id)
    if restaurant is None:
        raise RestaurantNotFound("Restaurant not found")
    return restaurant


def list_menu(restaurant_id: int):
    _validate_restaurant(restaurant_id)
    return product_repo.list_by_restaurant(restaurant_id)


def get_menu_item(restaurant_id: int, product_id: int):
    _validate_restaurant(restaurant_id)
    product = product_repo.get_by_id_for_restaurant(
        restaurant_id, product_id
    )
    if product is None:
        raise MenuItemNotFound("Menu item not found")
    return product


def create_menu_item(restaurant_id: int, data: dict):
    _validate_restaurant(restaurant_id)
    return product_repo.create(restaurant_id, data)


def update_menu_item(restaurant_id: int, product_id: int, changes: dict):
    _validate_restaurant(restaurant_id)
    try:
        return product_repo.update_by_id(restaurant_id, product_id, changes)
    except product_repo.ProductRecordNotFoundError:
        raise MenuItemNotFound("Menu item not found") from None


def delete_menu_item(restaurant_id: int, product_id: int):
    _validate_restaurant(restaurant_id)
    try:
        product_repo.delete_by_id(restaurant_id, product_id)
    except product_repo.ProductRecordNotFoundError:
        raise MenuItemNotFound("Menu item not found") from None
