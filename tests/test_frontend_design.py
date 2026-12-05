"""Shared page chrome, design tokens and self-hosted assets (#111)."""
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

FRONTEND = Path(__file__).resolve().parents[1] / "frontend"
CSS = (FRONTEND / "css" / "styles.css").read_text(encoding="utf-8")
NAV = {"./": "Restaurants", "create-restaurant.html": "Create a restaurant",
       "edit-restaurant.html": "Edit a restaurant", "orders.html": "Orders", "account.html": "Account"}
PAGES = {
    "index.html": "./", "create-restaurant.html": "create-restaurant.html",
    "edit-restaurant.html": "edit-restaurant.html", "restaurant.html": None, "menu-item.html": None,
    "register.html": None, "sign-in.html": None, "account.html": "account.html",
    "orders.html": "orders.html", "manage-orders.html": None,
    "reports.html": None, "manage-menu.html": None,
    "dispatch.html": None, "my-deliveries.html": None,
}
TEXT_PAIRS = [
    ("ink", "paper"), ("muted", "paper"), ("accent", "paper"), ("danger", "paper"),
    ("success", "paper"), ("ink", "surface"), ("muted", "surface"), ("accent", "surface"),
    ("danger", "surface"), ("on-accent", "accent"), ("accent", "accent-soft"),
]


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack, self.links, self.ids, self.urls = [], [], set(), []
        self._link = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.stack.append(tag)
        if "id" in attrs:
            self.ids.add(attrs["id"])
        self.urls += [attrs[key] for key in ("href", "src") if attrs.get(key)]
        if tag == "a":
            self._link = {**attrs, "text": "", "in_nav": "nav" in self.stack,
                          "in_header": "header" in self.stack}
            self.links.append(self._link)

    def handle_endtag(self, tag):
        if tag in self.stack:
            del self.stack[len(self.stack) - 1 - self.stack[::-1].index(tag):]
        if tag == "a":
            self._link = None

    def handle_data(self, data):
        if self._link is not None:
            self._link["text"] += data


def parse(name):
    page = Page()
    page.feed((FRONTEND / name).read_text(encoding="utf-8"))
    return page


def tokens(pattern):
    match = re.search(pattern, CSS, re.S | re.M)
    return dict(re.findall(r"--([\w-]+):\s*(#[0-9a-fA-F]{6})\s*;", match.group(1))) if match else {}


def luminance(hex_color):
    channels = [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


LIGHT = tokens(r"^:root\s*\{(.*?)\}")
DARK = {**LIGHT, **tokens(r"@media\s*\(prefers-color-scheme:\s*dark\)\s*\{\s*:root\s*\{(.*?)\}")}


@pytest.mark.parametrize("name,current", PAGES.items())
def test_every_page_shares_header_navigation_and_skip_link(name, current):
    page = parse(name)
    header = [link for link in page.links if link["in_header"]]
    assert header[0]["href"] == "#main" and header[0]["text"].strip() == "Skip to content"
    assert "main" in page.ids
    assert any(link["href"] == "./" and link["text"].strip() == "ByteBites" and not link["in_nav"]
               for link in header)
    nav = {link["href"]: link for link in header if link["in_nav"]}
    assert {href: link["text"].strip() for href, link in nav.items()} == NAV
    assert [href for href, link in nav.items() if link.get("aria-current") == "page"] == (
        [current] if current else [])


@pytest.mark.parametrize("scheme,palette", [("light", LIGHT), ("dark", DARK)])
@pytest.mark.parametrize("foreground,background", TEXT_PAIRS)
def test_text_tokens_meet_aa_contrast(scheme, palette, foreground, background):
    assert contrast(palette[foreground], palette[background]) >= 4.5


@pytest.mark.parametrize("scheme,palette", [("light", LIGHT), ("dark", DARK)])
def test_focus_ring_is_visible_against_page(scheme, palette):
    assert contrast(palette["focus"], palette["paper"]) >= 3


def test_focus_and_reduced_motion_are_styled():
    assert re.search(r":focus-visible\s*\{[^}]*outline:", CSS)
    assert "@media (prefers-reduced-motion: reduce)" in CSS


def test_assets_are_self_hosted():
    for name in PAGES:
        assert not [url for url in parse(name).urls if re.match(r"(https?:)?//", url)]
    fonts = re.findall(r"url\(\"?([^)\"]+)\"?\)", CSS)
    assert fonts and not [url for url in fonts if re.match(r"(https?:)?//", url)]
    for url in fonts:
        assert (FRONTEND / "css" / url).resolve().is_file()
    assert (FRONTEND / "fonts" / "OFL.txt").is_file()


def test_fonts_are_served_as_woff2(client):
    for url in re.findall(r"url\(\"?\.\./([^)\"]+)\"?\)", CSS):
        response = client.get(f"/app/{url}")
        assert response.status_code == 200
        assert response.headers["content-type"] == "font/woff2"

# Frontend feature tests: staff tools, menu management and product images.

def read_js(name):
    return (FRONTEND / "js" / name).read_text(encoding="utf-8")


def test_staff_links_are_available_for_correct_roles():
    source = read_js("staff-links.js")

    assert 'href: "manage-orders.html"' in source
    assert 'label: "Order board"' in source
    assert 'href: "manage-menu.html"' in source
    assert 'label: "Manage Menu"' in source
    assert 'href: "reports.html"' in source

    assert 'roles: ["restaurant_owner", "admin"]' in source
    assert 'roles: ["admin"]' in source
    assert "export function staffLinks(role)" in source
    assert "link.roles.includes(role)" in source


def test_account_page_connects_staff_links():
    source = read_js("account.js")

    assert 'import { staffLinks } from "./staff-links.js"' in source
    assert "showStaffLinks(customer.role)" in source
    assert "staffLinks(role)" in source
    assert 'document.querySelector("#staff-links")' in source
    assert "staffTools.hidden = links.length === 0" in source


def test_account_page_has_staff_tools_section():
    page = parse("account.html")

    assert "staff-tools" in page.ids
    assert "staff-links" in page.ids
    assert "staff-tools-heading" in page.ids


def test_manage_menu_page_loads_its_javascript():
    page = parse("manage-menu.html")

    assert "main" in page.ids
    assert "restaurant-picker" in page.ids
    assert any(
        url.endswith("js/manage-menu.js")
        for url in page.urls
    )


def test_manage_menu_page_has_menu_management_controls():
    html = (FRONTEND / "manage-menu.html").read_text(encoding="utf-8")

    assert "<form" in html
    assert "restaurant-picker" in html
    assert "menu" in html.lower()
    assert "name" in html.lower()
    assert "price" in html.lower()
    assert "description" in html.lower()


def test_menu_management_javascript_has_role_restrictions():
    source = read_js("manage-menu.js")

    assert "restaurant_owner" in source
    assert "admin" in source
    assert "role" in source.lower()


def test_menu_management_uses_crud_operations():
    source = read_js("menu-management.js")

    assert "fetchRestaurants" in source
    assert "fetchMenu" in source
    assert "createMenuItem" in source
    assert "updateMenuItem" in source
    assert "deleteMenuItem" in source

    assert "POST" in source
    assert "PATCH" in source
    assert "DELETE" in source


def test_menu_management_validates_menu_items():
    source = read_js("menu-management.js")

    assert "isMenuItem" in source
    assert "isMenuItemList" in source
    assert "isRestaurantList" in source


def test_menu_item_page_has_product_image():
    page = parse("menu-item.html")

    assert "item-image" in page.ids


def test_menu_item_javascript_handles_product_image():
    source = read_js("menu-item.js")

    assert "item-image" in source
    assert ".src" in source
