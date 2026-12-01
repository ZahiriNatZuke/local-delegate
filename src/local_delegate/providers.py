"""providers.py - profiles for `install --provider` (REQ-031).

A profile is data: the endpoint, one model per role (the direct equivalents of the local models,
decided 2026-11-29) and what the provider promises about the content that leaves the machine. The
API key is NOT here: it goes to the system credential store (`credential_store`) and is read by
the MCP process through `keychain.credential`.

Leaf module: standard library and the `keychain` leaf only, so `cli`, `install` and `setup` can
import it without cycles.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from . import keychain

ROLES = ("mechanical", "long", "code", "vision")

# Environment variable per role, the same ones `config.py` reads.
ROLE_ENV = {
    "mechanical": "LOCAL_DELEGATE_MODEL_MECHANICAL",
    "long": "LOCAL_DELEGATE_MODEL_LONG",
    "code": "LOCAL_DELEGATE_MODEL_CODE",
    "vision": "LOCAL_DELEGATE_MODEL_VISION",
}

# Privacy notes: the catalog key `install.provider.privacy.<note>` says it in Spanish and English.
PRIVACY_ZERO_RETENTION = "zero_retention"  # OpenRouter: only ZDR providers, `provider` block
PRIVACY_EU = "eu"  # Scaleway: hosted in the EU, retention per its terms
PRIVACY_UNKNOWN = "unknown"  # custom endpoint: we know nothing about it

CATALOG_TIMEOUT_S = 8.0


@dataclass(frozen=True)
class Profile:
    name: str
    base_url: str | None
    models: dict[str, str] = field(default_factory=dict)
    privacy: str = PRIVACY_UNKNOWN
    needs_key: bool = True
    # `LOCAL_DELEGATE_BACKEND_KIND` for the entry: "other" (a paid API: no `/running`, spend
    # panel) for the known providers; None for `custom`, whose kind is detected by its host or
    # declared with `install --backend-kind` (T91, H12).
    kind: str | None = "other"


# Catalogs checked on 2026-11-30 (T91, H7): OpenRouter's public `GET /models` lists
# `qwen/qwen3.6-35b-a3b` with `image` among its input modalities, and Scaleway's supported-models
# page (scaleway/docs-content, `pages/generative-apis/reference-content/supported-models.mdx`)
# lists `qwen3.6-35b-a3b` as "Text, Code, Vision": so `vision` is Qwen3.6 as decided. Scaleway has
# no Gemma 3 4B (its only Gemma 3 is the 27B, end of life on 2026-08-01), so its `mechanical` is the
# smallest Gemma it serves, Gemma 4 26B A4B, the same model as `long`.
# Decision 7 puts `code` on Inkling 2 Mini where the provider has it (as the local `code` role since
# 0.56.0): OpenRouter's `GET /models` lists `thinkingmachines/inkling-2-mini` (checked on
# 2026-11-30, T92); Scaleway's page does not, so its `code` stays on Qwen3.6.
PROFILES: dict[str, Profile] = {
    "openrouter": Profile(
        name="openrouter",
        base_url="https://openrouter.ai/api/v1",
        models={
            "mechanical": "google/gemma-3-4b-it",
            "long": "google/gemma-4-26b-a4b-it",
            "code": "thinkingmachines/inkling-2-mini",
            "vision": "qwen/qwen3.6-35b-a3b",
        },
        privacy=PRIVACY_ZERO_RETENTION,
    ),
    "scaleway": Profile(
        name="scaleway",
        base_url="https://api.scaleway.ai/v1",
        models={
            "mechanical": "gemma-4-26b-a4b-it",
            "long": "gemma-4-26b-a4b-it",
            "code": "qwen3.6-35b-a3b",
            "vision": "qwen3.6-35b-a3b",
        },
        privacy=PRIVACY_EU,
    ),
    # Any OpenAI-compatible endpoint: URL and models come from the command line.
    "custom": Profile(name="custom", base_url=None, needs_key=False, kind=None),
}

PROVIDER_NAMES = tuple(PROFILES)


class ProviderError(ValueError):
    """A profile that cannot be built from what the user passed (message is a catalog key)."""

    def __init__(self, key: str, **values: object) -> None:
        super().__init__(key)
        self.key = key
        self.values = values


def resolve(
    name: str, base_url: str | None = None, models: Mapping[str, str | None] | None = None
) -> Profile:
    """The profile `name` with the user's overrides. `custom` needs `base_url`."""
    profile = PROFILES.get(name)
    if profile is None:
        raise ProviderError("install.provider.unknown", provider=name)
    chosen = dict(profile.models)
    chosen.update({role: value for role, value in (models or {}).items() if value})
    url = (base_url or profile.base_url or "").strip() or None
    if url is None:
        raise ProviderError("install.provider.needs_base_url", provider=name)
    if not url.lower().startswith(("https://", "http://")):
        raise ProviderError("install.provider.bad_url", url=url)
    # T91, H9: the same rule as `setup --join`: plain http only to this machine, since the key
    # and the content would travel in clear text to any other host.
    if url.lower().startswith("http://") and not _is_loopback(url):
        raise ProviderError("install.provider.insecure_url", url=url)
    return Profile(
        name=profile.name,
        base_url=url.rstrip("/"),
        models=chosen,
        privacy=profile.privacy,
        needs_key=profile.needs_key,
        kind=profile.kind,
    )


def client_env(profile: Profile) -> dict[str, str]:
    """Variables for the MCP entry: endpoint kind (if the profile has one), one model per role.

    Never the key.
    """
    env = {"LOCAL_DELEGATE_BACKEND_KIND": profile.kind} if profile.kind else {}
    for role in ROLES:
        model = profile.models.get(role)
        if model:
            env[ROLE_ENV[role]] = model
    return env


_LOOPBACK = {"localhost", "127.0.0.1", "::1"}


def _is_loopback(url: str) -> bool:
    try:
        host = (urlsplit(url).hostname or "").lower()
    except ValueError:
        return False
    return host in _LOOPBACK


class SameOriginRedirect(urllib.request.HTTPRedirectHandler):
    """Follows a redirect only to the same scheme, host and port, and only then with the key.

    `urllib` copies the request headers to the redirected request, so an `Authorization` added
    with `add_header` would go to whatever host or `http://` URL the server names (T91, H8). A
    redirect to another origin is refused (urllib raises the 3xx as an `HTTPError`).
    """

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if keychain.origin(req.full_url) != keychain.origin(newurl):
            return None
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        auth = req.get_header("Authorization")
        if new is not None and auth:
            new.add_unredirected_header("Authorization", auth)
        return new


def key_safe_opener() -> urllib.request.OpenerDirector:
    """An opener with no environment proxy (T87) and no key across origins (H8)."""
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), SameOriginRedirect())


def catalog_ids(
    base_url: str, key: str, *, timeout_s: float = CATALOG_TIMEOUT_S
) -> set[str] | None:
    """The model ids the endpoint lists on `GET /models`, or None if it cannot be read.

    No environment proxy (the key must not travel through `HTTP_PROXY`, T87). Any failure is
    None: the check is advisory and must never block an install.
    """
    try:
        request = urllib.request.Request(f"{base_url.rstrip('/')}/models", method="GET")
        if key:
            # Unredirected: only `SameOriginRedirect` carries it, and only to the same origin.
            request.add_unredirected_header("Authorization", f"Bearer {key}")
        opener = key_safe_opener()
        with opener.open(request, timeout=timeout_s) as response:
            payload = json.loads(response.read(2_000_000).decode("utf-8", "replace"))
        return {str(item["id"]) for item in payload["data"] if "id" in item}
    except (urllib.error.URLError, OSError, ValueError, KeyError, TypeError):
        return None


def missing_models(profile: Profile, ids: set[str]) -> list[str]:
    """Models of the profile that the catalog does not list (sorted, without repeats)."""
    return sorted({model for model in profile.models.values() if model and model not in ids})
