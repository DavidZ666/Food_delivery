import { apiRequest } from "./api.js";
import { getCustomer, getToken } from "./session.js";
import { createFormUi } from "./form-ui.js";

const accessStatus = document.querySelector("#access-status");
const management = document.querySelector("#menu-management");
const restaurantPicker = document.querySelector("#restaurant-picker");
const pickerStatus = document.querySelector("#picker-status");
const menuSection = document.querySelector("#menu-section");
const menuStatus = document.querySelector("#menu-status");
const menuList = document.querySelector("#menu-list");
const formSection = document.querySelector("#item-form-section");
const form = document.querySelector("#menu-item-form");
const formStatus = document.querySelector("#form-status");
const formUi = createFormUi(form, formStatus);

let restaurantId = null;
let editingItem = null;

async function loadRestaurants() {
  try {
    const restaurants = await apiRequest("/restaurants");
    if (!Array.isArray(restaurants)) {
      throw new Error("The server returned an invalid restaurant list.");
    }

    for (const restaurant of restaurants) {
      const option = document.createElement("option");
      option.value = restaurant.id;
      option.textContent = restaurant.name;
      restaurantPicker.append(option);
    }

    pickerStatus.textContent = restaurants.length
      ? "Choose a restaurant to manage its menu."
      : "No restaurants found.";
  } catch (error) {
    pickerStatus.textContent = error.message;
  }
}

function renderMenu(items) {
  menuList.replaceChildren();

  for (const item of items) {
    const row = document.createElement("li");
    const title = document.createElement("h3");
    title.textContent = item.name;

    const summary = document.createElement("p");
    summary.textContent = `${item.category} · $${item.price.toFixed(2)} · ` +
      (item.is_available ? "Available" : "Unavailable");

    const editButton = document.createElement("button");
    editButton.type = "button";
    editButton.textContent = "Edit";
    editButton.addEventListener("click", () => editItem(item));

    const deleteButton = document.createElement("button");
    deleteButton.type = "button";
    deleteButton.textContent = "Delete";
    deleteButton.addEventListener("click", () => removeItem(item));

    row.append(title, summary, editButton, deleteButton);
    menuList.append(row);
  }

  menuStatus.textContent = items.length
    ? `${items.length} menu item(s).`
    : "No menu items available.";
}

async function loadMenu() {
  menuSection.hidden = false;
  formSection.hidden = false;
  menuList.replaceChildren();
  menuStatus.textContent = "Loading menu...";

  try {
    const items = await apiRequest(
      `/restaurants/${encodeURIComponent(restaurantId)}/menu`
    );

    if (!Array.isArray(items)) {
      throw new Error("The server returned an invalid menu.");
    }

    renderMenu(items);
  } catch (error) {
    menuStatus.textContent = error.message;
  }
}

function editItem(item) {
  editingItem = item;

  form.elements.name.value = item.name ?? "";
  form.elements.description.value = item.description ?? "";
  form.elements.price.value = item.price ?? "";
  form.elements.category.value = item.category ?? "";
  form.elements.image.value = item.image ?? "";
  form.elements.is_available.checked = Boolean(item.is_available);

  document.querySelector("#item-form-heading").textContent = "Edit menu item";
  document.querySelector("#save-item").textContent = "Save changes";
  document.querySelector("#cancel-edit").hidden = false;
  formSection.hidden = false;
}

function resetForm() {
  form.reset();
  editingItem = null;
  formUi.clearErrors();
  formUi.showStatus("", "");
  document.querySelector("#item-form-heading").textContent = "Add menu item";
  document.querySelector("#save-item").textContent = "Add menu item";
  document.querySelector("#cancel-edit").hidden = true;
}

async function removeItem(item) {
  if (!window.confirm(`Delete "${item.name}"?`)) return;

  try {
    await apiRequest(
      `/restaurants/${encodeURIComponent(restaurantId)}/menu/${encodeURIComponent(item.product_id)}`,
      { method: "DELETE" }
    );
    await loadMenu();
  } catch (error) {
    menuStatus.textContent = error.message;
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  formUi.clearErrors();

  const values = {
    name: form.elements.name.value.trim(),
    description: form.elements.description.value.trim(),
    price: Number(form.elements.price.value),
    category: form.elements.category.value.trim(),
    image: form.elements.image.value.trim(),
    is_available: form.elements.is_available.checked,
  };

  if (!values.name) {
    formUi.showFieldErrors({ name: "Enter an item name." });
    return;
  }

  if (!Number.isFinite(values.price) || values.price <= 0) {
    formUi.showFieldErrors({ price: "Enter a valid price." });
    return;
  }

  if (!values.category) {
    formUi.showFieldErrors({ category: "Enter a category." });
    return;
  }

  try {
    const wasEditing = Boolean(editingItem);
    const path = editingItem
      ? `/restaurants/${encodeURIComponent(restaurantId)}/menu/${encodeURIComponent(editingItem.product_id)}`
      : `/restaurants/${encodeURIComponent(restaurantId)}/menu`;

    await apiRequest(path, {
      method: wasEditing ? "PATCH" : "POST",
      body: values,
    });

    resetForm();
    formUi.showStatus(
      wasEditing ? "Menu item updated." : "Menu item added.",
      "success"
    );
    await loadMenu();
  } catch (error) {
    formUi.showStatus(error.message, "error");
  }
});

restaurantPicker.addEventListener("change", () => {
  restaurantId = restaurantPicker.value;

  if (!restaurantId) {
    menuSection.hidden = true;
    formSection.hidden = true;
    return;
  }

  resetForm();
  loadMenu();
});

document.querySelector("#cancel-edit").addEventListener("click", resetForm);

async function initializePage() {
  const customer = getCustomer();

  if (!getToken() || !customer || !["restaurant_owner", "admin"].includes(customer.role)) {
    accessStatus.textContent =
      "You must be a restaurant owner or admin to manage menus.";
    return;
  }

  management.hidden = false;
  accessStatus.textContent = "Loading restaurants...";
  await loadRestaurants();
  accessStatus.textContent = "";
}

initializePage();
