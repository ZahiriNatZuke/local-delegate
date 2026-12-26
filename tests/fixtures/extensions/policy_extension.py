"""An extension with a policy provider, a call guard and an event sink that record what they get.

A policy file is `mode` and a `[rules]` table of `glob = action`; the globs are matched against the
path relative to the file's folder, and a path with no rule has no answer.
"""

from __future__ import annotations

import fnmatch
import tomllib
from pathlib import Path

from local_delegate import extensions

asked: list[tuple[Path, Path]] = []
intents: list[dict] = []
events: list[dict] = []


def clear() -> None:
    asked.clear()
    intents.clear()
    events.clear()


def provide(path: Path, policy_file: Path) -> extensions.PolicyDecision | None:
    asked.append((path, policy_file))
    policy = tomllib.loads(policy_file.read_text(encoding="utf-8"))
    relative = path.relative_to(policy_file.parent).as_posix()
    for glob, action in policy.get("rules", {}).items():
        if fnmatch.fnmatch(relative, glob):
            return extensions.PolicyDecision(action, policy["mode"], glob)
    return None


def register(registry: extensions.Registry) -> None:
    registry.add_policy_provider(provide)
    registry.add_call_guard(intents.append)
    registry.add_event_sink(events.append)
