"""The panel must not credit Claude with what is true for any client (REQ-010).

local-delegate is used from Claude, Codex and OpenCode. A panel text may name Claude only when the
figure or the name really is Claude's; the keys that may are a closed list, each with its reason.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

CATALOGS = Path(__file__).resolve().parent.parent / "src" / "local_delegate" / "resources" / "i18n"
LANGUAGES = ("es", "en")

ALLOWED = {
    "panel.label.client.claude-ai": "name of the client",
    "panel.label.client.claude-code": "name of the client",
    "panel.label.client.claude-desktop": "name of the client",
    "panel.kpi.saved.tip": "the tokens are estimated with Claude's densities",
    "panel.foot.tokens": "the tokens are estimated with Claude's densities",
    "panel.help.body_html": "the tokens are estimated with Claude's densities",
    "panel.cost.title": "the dollar figure only exists at Claude API prices",
    "panel.cost.valued_hint": "only Claude tokens of the priced delegations",
    "panel.cost.line.counterfactual": "the price comparison is Claude reading the file",
    "panel.quota.title": "the quota is measured only from the Claude Code statusline",
}


def _naming_claude(language: str) -> set[str]:
    catalog = json.loads((CATALOGS / language / "panel.json").read_text(encoding="utf-8"))
    return {key for key, text in catalog.items() if "claude" in text.lower()}


@pytest.mark.parametrize("language", LANGUAGES)
def test_only_the_listed_keys_name_claude(language):
    unexpected = _naming_claude(language) - set(ALLOWED)
    assert not unexpected, f"{language}: these panel texts name Claude: {sorted(unexpected)}"


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_listed_key_still_names_claude(language):
    """A stale entry would let a later text name Claude unnoticed; it also keeps es and en alike."""
    stale = set(ALLOWED) - _naming_claude(language)
    assert not stale, f"{language}: listed but no longer naming Claude: {sorted(stale)}"
