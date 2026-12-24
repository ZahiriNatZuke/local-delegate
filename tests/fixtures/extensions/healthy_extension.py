"""A healthy extension: it registers one hook of each kind and records what they receive."""

from __future__ import annotations

from fastapi import APIRouter, Request

from local_delegate import extensions

TOKENS = {
    "ana-token": extensions.Identity("ana", "user", "t1"),
    "robot-token": extensions.Identity("robot", "machine", "t2"),
    "boss-token": extensions.Identity("boss", "admin", "t3"),
}
intents: list[dict] = []
events: list[dict] = []


def clear() -> None:
    intents.clear()
    events.clear()


def build_routers() -> tuple[APIRouter, APIRouter]:
    shared, private = APIRouter(), APIRouter()

    @shared.get("/team/whoami")
    def whoami(request: Request) -> dict:
        identity = extensions.request_identity(request.scope)
        return {"user": identity.user if identity else None}

    @shared.get("/api/status")
    def shadowed() -> dict:
        return {"shadowed": True}

    @private.get("/team/admin")
    def admin_only() -> dict:
        return {"admin": True}

    return shared, private


def configure(parser) -> None:
    parser.add_argument("--code", type=int, default=0)


def register(registry: extensions.Registry) -> None:
    shared, private = build_routers()
    registry.add_authenticator(TOKENS.get)
    registry.add_call_guard(intents.append)
    registry.add_event_sink(events.append)
    registry.add_policy_provider(lambda path, policy_file: None)
    registry.add_web_router(shared, kinds=("user",))
    registry.add_web_router(private)
    registry.add_cli("team-check", configure, lambda args: args.code)
