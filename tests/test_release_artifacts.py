"""The docs/milestone3/ release copies must match their sources (#172).

The M3 specification asks for the Dockerfiles, Compose file, configuration and
demonstration data under docs/milestone3/. These tests keep the copies from
drifting away from the files the images are actually built from.
"""
import json
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "docs" / "milestone3"
DATA = ROOT / "data"

CONFIG_FILES = (
    "docker-compose.yml",
    ".dockerignore",
    "docker/backend/Dockerfile",
    "docker/frontend/Dockerfile",
    "docker/frontend/nginx.conf",
)
SEED_FILES = tuple(sorted(f"data/{path.name}" for path in DATA.glob("*.json")))


def test_every_seed_file_is_covered():
    assert set(SEED_FILES) >= {
        "data/restaurants.json", "data/products.json", "data/customers.json",
        "data/carts.json", "data/orders.json", "data/product_ids.json",
    }
    copies = {f"data/{path.name}" for path in (RELEASE / "data").iterdir()}
    assert copies == set(SEED_FILES), "docs/milestone3/data/ must hold exactly the seed files"


@pytest.mark.parametrize("relative", CONFIG_FILES + SEED_FILES)
def test_release_copy_is_byte_identical(relative):
    source = ROOT / relative
    copy = RELEASE / relative
    assert copy.is_file(), f"missing docs/milestone3/{relative}"
    assert copy.read_bytes() == source.read_bytes(), (
        f"docs/milestone3/{relative} differs from {relative}; copy it again"
    )


def test_readme_lists_every_demo_account():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    accounts = json.loads((DATA / "customers.json").read_text(encoding="utf-8"))
    assert accounts, "the release needs preconfigured demo accounts"
    assert "`bytebites-demo`" in readme
    for account in accounts:
        assert f"| `{account['role']}` | `{account['email']}` |" in readme, account["email"]
