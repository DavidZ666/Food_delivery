
import { ApiError, apiRequest } from "./api.js";

export const INVALID_MENU_ITEM =
  "The server returned an invalid menu item.";

export const INVALID_RESTAURANTS =
  "The server returned an invalid restaurant list.";

function isValidId(value) {
  return Number.isSafeInteger(value) && value > 0;
}

export function isMenuItem(item) {
  return (
    item !== null &&
    typeof item === "object" &&
    isValidId(item.product_id) &&
    isValidId(item.restaurant_id) &&
    typeof item.name === "string" &&
    typeof item.description === "string" &&
    typeof item.price === "number" &&
    Number.isFinite(item.price) &&
    item.price > 0 &&
    typeof item.category === "string" &&
    typeof item.image === "string" &&
    typeof item.is_available === "boolean"
  );
}

export function isMenuItemList(items) {
  return Array.isArray(items) && items.every(isMenuItem);
}

export function isRestaurantList(restaurants) {
  return (
    Array.isArray(restaurants) &&
    restaurants.every(
      (restaurant) =>
        restaurant !== null &&
        typeof restaurant === "object" &&
        isValidId(restaurant.id) &&
        typeof restaurant.name === "string"
    )
  );
}

function validateIds(restaurantId, productId = null) {
  if (!isValidId(restaurantId)) {
    throw new TypeError("A valid restaurant ID is required.");
  }

  if (productId !== null && !isValidId(productId)) {
    throw new TypeError("A valid menu item ID is required.");
  }
}

export async function fetchRestaurants(request = apiRequest) {
  const restaurants = await request("/restaurants");

  if (!isRestaurantList(restaurants)) {
    throw new ApiError(INVALID_RESTAURANTS);
  }

  return restaurants;
}

export async function fetchMenu(restaurantId, request = apiRequest) {
  validateIds(restaurantId);

  const items = await request(
    `/restaurants/${restaurantId}/menu`
  );

  if (
    !isMenuItemList(items) ||
    items.some((item) => item.restaurant_id !== restaurantId)
  ) {
    throw new ApiError(INVALID_MENU_ITEM);
  }

  return items;
}

export async function createMenuItem(
  restaurantId,
  item,
  request = apiRequest
) {
  validateIds(restaurantId);

  const created = await request(
    `/restaurants/${restaurantId}/menu`,
    {
      method: "POST",
      body: item,
    }
  );

  if (
    !isMenuItem(created) ||
    created.restaurant_id !== restaurantId
  ) {
    throw new ApiError(INVALID_MENU_ITEM);
  }

  return created;
}

export async function updateMenuItem(
  restaurantId,
  productId,
  changes,
  request = apiRequest
) {
  validateIds(restaurantId, productId);

  const updated = await request(
    `/restaurants/${restaurantId}/menu/${productId}`,
    {
      method: "PATCH",
      body: changes,
    }
  );

  if (
    !isMenuItem(updated) ||
    updated.restaurant_id !== restaurantId ||
    updated.product_id !== productId
  ) {
    throw new ApiError(INVALID_MENU_ITEM);
  }

  return updated;
}

export async function deleteMenuItem(
  restaurantId,
  productId,
  request = apiRequest
) {
  validateIds(restaurantId, productId);

  await request(
    `/restaurants/${restaurantId}/menu/${productId}`,
    {
      method: "DELETE",
    }
  );
}
