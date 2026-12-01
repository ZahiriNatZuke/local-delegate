"""REQ-041: the plugin metadata that both marketplaces publish is complete and carries no personal data.

The marketplace entries are what Claude Code and Cline list, so a missing field or a stray e-mail
address there ships to every reader. Version and source checks live in test_plugin_package.py.
"""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO_MARKETPLACE = ROOT / ".claude-plugin" / "marketplace.json"
PACKAGED_MARKETPLACE = (
    ROOT
    / "src"
    / "local_delegate"
    / "resources"
    / "claude-plugin"
    / ".claude-plugin"
    / "marketplace.json"
)
REQUIRED_ENTRY_FIELDS = (
    "name",
    "source",
    "version",
    "description",
    "category",
    "keywords",
    "license",
)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_each_marketplace_entry_has_the_listing_fields():
    for marketplace in (REPO_MARKETPLACE, PACKAGED_MARKETPLACE):
        for entry in _load(marketplace)["plugins"]:
            missing = [field for field in REQUIRED_ENTRY_FIELDS if not entry.get(field)]
            assert not missing, (marketplace, entry.get("name"), missing)


def test_listing_description_is_english_ascii_text():
    for marketplace in (REPO_MARKETPLACE, PACKAGED_MARKETPLACE):
        for entry in _load(marketplace)["plugins"]:
            assert entry["description"].isascii(), (marketplace, entry["name"])


def test_marketplaces_carry_no_personal_details():
    for marketplace in (REPO_MARKETPLACE, PACKAGED_MARKETPLACE):
        text = marketplace.read_text(encoding="utf-8")
        assert not EMAIL.search(text), marketplace
        assert not re.search(r"\+?\d[\d \-()]{7,}\d", text), marketplace
