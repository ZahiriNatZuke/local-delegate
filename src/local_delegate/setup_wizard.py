"""`local-delegate setup` on a terminal: it asks four things at most, shows what it is going to do and
does it (REQ-012). All the knowledge is in `setup_engine`; here there are only questions and answers.
"""

from __future__ import annotations

import getpass
import re
from collections.abc import Callable
from pathlib import Path

from . import setup, setup_engine
from .i18n import t

_YES = frozenset({"s", "si", "sí", "y", "yes"})
_NO = frozenset({"n", "no"})
_TRIES = 3


class _Cancelled(Exception):
    """The person left, or said no: nothing has been written."""


class Wizard:
    def __init__(
        self,
        home: Path | None = None,
        *,
        ask: Callable[[str], str] = input,
        ask_secret: Callable[[str], str] = getpass.getpass,
        say: Callable[[str], None] = print,
    ) -> None:
        self.home = home
        self.ask, self.ask_secret, self.say = ask, ask_secret, say
        self._writing = False

    # --- Ways of asking ---------------------------------------------------------------------------
    def _until(self, question: str, understand: Callable[[str], object]) -> object:
        for _ in range(_TRIES):
            answer = understand(self.ask(question).strip())
            if answer is not None:
                return answer
            self.say(t("setup.wizard.not_understood"))
        raise _Cancelled

    def _yes(self, question: str) -> bool:
        def understand(text: str) -> bool | None:
            text = text.lower()
            return True if not text or text in _YES else False if text in _NO else None

        return bool(self._until(question, understand))

    def _pick(self, question: str, options: list[tuple[object, str]]) -> object:
        for number, (_value, text) in enumerate(options, 1):
            self.say(f"  {number}. {text}")

        def understand(text: str) -> tuple | None:
            if not text:
                return (options[0][0],)
            valid = text.isdecimal() and 1 <= int(text) <= len(options)
            return (options[int(text) - 1][0],) if valid else None

        return self._until(question, understand)[0]  # type: ignore[index]

    # --- The questions ----------------------------------------------------------------------------
    def _clients(self, found: dict) -> tuple[str, ...]:
        present = [client["id"] for client in found["clients"] if client["present"]]
        names = [t(f"install.credential.client.{client}") for client in present]
        self.say(t("setup.wizard.found"))
        for number, name in enumerate(names, 1):
            self.say(f"  {number}. {name}")

        def understand(text: str) -> tuple[str, ...] | None:
            text = text.lower()
            if not text or text in _YES:
                return tuple(present)
            parts = [part for part in re.split(r"[\s,]+", text) if part]
            if all(part.isdecimal() and 1 <= int(part) <= len(present) for part in parts):
                return tuple(present[int(part) - 1] for part in parts)
            return None

        return self._until(t("setup.wizard.clients"), understand)  # type: ignore[return-value]

    def _backend(self, found: dict) -> dict:
        backend, advice = found["backend"], found["machine"]["recommendation"]
        options: list[tuple[object, str]] = []
        if backend["elsewhere"]:
            options.append(("keep", t("setup.wizard.backend.elsewhere", url=backend["url"])))
        elif backend["answers"]:
            options.append(("keep", t("setup.wizard.backend.answers", url=backend["url"])))
        if advice["kind"] == setup.KIND_LOCAL and not backend["answers"]:
            options.append(("local", t("setup.wizard.backend.local", tier=advice["tier"])))
        options.append(("remote", t("setup.wizard.backend.remote")))
        options.append(("provider", t("setup.wizard.backend.provider")))
        if options[0][0] != "keep":
            options.append(("keep", t("setup.wizard.backend.later", url=backend["url"])))
        self.say("")
        self.say(t("setup.wizard.backend"))
        kind = self._pick(t("setup.wizard.pick"), options)
        if kind == "remote":

            def understand(text: str) -> str | None:
                try:
                    return setup.normalize_join_url(text)
                except setup.SetupError as exc:
                    self.say(str(exc))
                    return None

            return {"backend": kind, "url": self._until(t("setup.wizard.url"), understand)}
        if kind == "provider":
            # `custom` needs an address and the names of its models: that is `install --provider`.
            names = [(name, name) for name in found["providers"] if name != "custom"]
            return {"backend": kind, "provider": self._pick(t("setup.wizard.pick"), names)}
        return {"backend": kind}

    def _service(self, found: dict, backend: dict) -> bool:
        if backend["backend"] in ("remote", "provider"):
            return False
        if backend["backend"] == "keep" and found["backend"]["elsewhere"]:
            return False
        if found["service"]["registered"]:
            return True
        self.say("")
        return self._yes(t("setup.wizard.service"))

    # --- The run ----------------------------------------------------------------------------------
    def _event(self, event: dict) -> None:
        kind = event["event"]
        if kind == "started":
            self.say(f"[{event['kind']}] {event['target']}")
        elif kind == "failed":
            self.say("    " + t("setup.wizard.failed", detail=event["detail"]))
        elif kind == "skipped":
            self.say(t("setup.wizard.skipped", kind=event["kind"], target=event["target"]))
        elif kind == "done" and event["detail"]:
            self.say(f"    {event['detail']}")

    def _diagnose(self) -> None:
        self.say("")
        self.say(t("setup.wizard.checking"))
        answer = setup_engine.verify(self.home)
        for item in answer["checks"]:
            if item["status"] in ("warn", "missing"):
                self.say(f"  - {item['detail']}")
                if item["fix"]:
                    self.say(f"      {item['fix']}")
        self.say(t("setup.wizard.all_good" if answer["ok"] else "setup.wizard.some_warnings"))

    def _run(self) -> int:
        found = setup_engine.detect(self.home)
        if not any(client["present"] for client in found["clients"]):
            self.say(t("setup.wizard.no_clients"))
            return 1
        clients = self._clients(found)
        backend = self._backend(found)
        service = self._service(found, backend)
        choices = setup_engine.Choices.from_json(
            {"clients": list(clients), "service": service, **backend}
        )
        approved = setup_engine.plan(choices, self.home)
        self.say("")
        self.say(t("setup.wizard.summary"))
        for step in approved["steps"]:
            self.say(f"  - [{step['kind']}] {step['target']} — {step['detail']}")
        for note in approved["notes"]:
            self.say(f"  * {note}")
        if not self._yes(t("setup.wizard.confirm")):
            raise _Cancelled
        key = self.ask_secret(t("setup.wizard.key")).strip() if approved["needs_key"] else None
        self._writing = True
        done = setup_engine.apply(approved, self._event, self.home, key=key)
        if not done:
            self.say(t("setup.wizard.incomplete"))
        self._diagnose()
        self.say(t("setup.wizard.restart"))
        return 0 if done else 1

    def run(self) -> int:
        try:
            return self._run()
        except setup_engine.EngineError as exc:
            self.say(str(exc))
            return 2
        except (_Cancelled, EOFError, KeyboardInterrupt):
            if self._writing:
                raise  # it is not true any more that nothing was written
            self.say(t("setup.wizard.cancelled"))
            return 1
