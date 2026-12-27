"""Puerta del puerto del daemon: un token para el endpoint MCP, el dashboard y `/api/*`.

Middleware ASGI puro, no de Starlette, y a propósito. El daemon sirve **una** app raíz —la del
transporte MCP— con el dashboard montado en `/`, así que envolver esa raíz cubre todo lo que
escucha en el puerto de una sola vez. Un `add_middleware` de Starlette dependería de a qué app se
lo añadas y dejaría fuera lo montado por debajo; envolver el ASGI no admite esa duda.

**Tres formas de presentar el mismo secreto**, porque hay tres clases de cliente y ninguna se puede
sacrificar:

- ``Authorization: Bearer <token>`` — clientes MCP y línea de comandos. Es lo que un cliente HTTP
  escribe en su entrada de configuración referenciando una variable de entorno, sin que el secreto
  toque un fichero.
- ``Authorization: Basic <base64(usuario:token)>`` — el navegador, la **primera** vez. Un navegador
  no manda una cabecera Bearer por escribir una URL, y sin esto el dashboard quedaría inalcanzable
  para su único usuario real. Con Basic, el navegador pide las credenciales él solo al recibir el
  401 y no hacen falta pantalla de login ni CSRF. El usuario da igual: solo se compara la clave.
- ``Cookie: ld_session=<expiración>.<firma>`` — el navegador, **a partir de la segunda**. Basic solo
  lo recuerda el navegador mientras la ventana vive y por origen exacto, así que en la práctica el
  panel volvía a pedir el token al reabrir el navegador y otra vez al entrar por `localhost` en vez
  de por `127.0.0.1`. Un dashboard que pide un secreto largo varias veces al día es un dashboard
  que se acaba desprotegiendo, así que la sesión es lo que hace que el token *siga puesto*.

La sesión no guarda estado en ninguna parte: la cookie lleva su propia expiración firmada con
HMAC-SHA256 **usando el token como clave**. Eso da tres propiedades gratis y sin fichero que
mantener: no se puede fabricar sin conocer el token, no se puede alargar sin invalidar la firma, y
**rotar el token invalida todas las sesiones** por el mero hecho de rotarlo.

Sin token configurado el middleware ni se instala, de modo que el coste para quien no lo usa es
exactamente cero.

**Extensions** (`local_delegate.extensions`, REQ-017) change three things, all here so that both
mounts of the panel (`daemon.build_app` and `metrics.run_in_thread`) get them from `protect`:

- with an authenticator registered, or an installed extension that did not load, the gate goes up
  even with no port token (then nobody gets in without an authenticator's identity);
- a Bearer that is not the port token is shown to the authenticators, and the identity found goes
  into the ASGI scope (`extensions.IDENTITY_SCOPE_KEY`). It never gets a cookie: the session is
  signed with the port token and stands for it;
- an identity that is not `admin` only reaches the routes an extension registered for its kind
  (`ExtensionRoutes`): it is never handed to the core's app, so a new core route is closed to it.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import re
import secrets
import threading
import time
import urllib.parse
from collections.abc import Iterable, Iterator
from typing import Any

import anyio.to_thread

from .. import config, extensions, i18n

_REALM = 'Basic realm="local-delegate", charset="UTF-8"'

#: The challenge when there is no port token: a browser has nothing to type.
_BEARER_REALM = 'Bearer realm="local-delegate"'

#: Nombre de la cookie de sesión.
COOKIE = "ld_session"

#: Prefijo firmado junto a la expiración. Va dentro del mensaje del HMAC, no al lado: si un día
#: cambia el formato de la cookie, subir la versión invalida de golpe las emitidas con el viejo en
#: vez de dejar dos interpretaciones posibles del mismo texto.
_VERSION = "ld-session|v1"

#: Un año. La sesión se renueva sola en cada visita, así que quien use el panel con alguna
#: regularidad no vuelve a ver la petición de credenciales.
DEFAULT_DURATION = 365 * 24 * 3600

#: The turn endpoint's three routes (concurrency PC+Mac, REQ-016): `PortToken` lets them through
#: without its token because they check their own secret (`web/turn_api.py`: the port token OR the
#: backend's key, Bearer only). Exact method and path, never a prefix: `/api/turn/x`, `/api/turn/`
#: plus `..`, `//api/turn/acquire` or a `GET` still need the port token.
TURN_ACQUIRE_PATH = "/api/turn/acquire"
TURN_HEARTBEAT_PATH = "/api/turn/heartbeat"
TURN_RELEASE_PATH = "/api/turn/release"
TURN_ROUTES: frozenset[tuple[str, str]] = frozenset(
    ("POST", path) for path in (TURN_ACQUIRE_PATH, TURN_HEARTBEAT_PATH, TURN_RELEASE_PATH)
)


#: The identity proof the mod asks for before it sends the token anywhere (REQ-017). Exact method
#: and path: it answers with an HMAC of the caller's nonce, never with the token, so it needs no token.
IDENTITY_PATH = "/api/identity"
IDENTITY_ROUTE = ("GET", IDENTITY_PATH)
_IDENTITY_DOMAIN = "ld-identity|v1|"
#: The nonce is lower-case hex, 16 to 64 characters (the mod sends 32): nothing else is signed.
_NONCE = re.compile(r"[0-9a-f]{16,64}")


#: Where `local-delegate panel` signs the browser in: a POST with a code that works once.
ENTER_PATH = "/api/enter"
ENTER_ROUTE = ("POST", ENTER_PATH)
ENTER_SECONDS = 60
_ENTER_DOMAIN = "ld-enter|v1|"
_ENTER_CODE = re.compile(r"([0-9]{1,16})\.([0-9a-f]{32})\.([0-9a-f]{64})")
_ENTER_MAX_BODY = 1024
#: How far ahead of this clock a code may be: both ends are this machine.
_ENTER_SKEW_MS = 2000


def _enter_signature(token: str, issued: str, nonce: str) -> str:
    message = f"{_ENTER_DOMAIN}{issued}|{nonce}".encode("ascii")
    return hmac.new(token.encode("utf-8"), message, hashlib.sha256).hexdigest()


def enter_code(token: str, now: float | None = None) -> str:
    """A code that opens one browser session: the moment, a nonce and their signature with the token,
    which is not in it and cannot be worked out from it."""
    issued, nonce = (
        str(int((now if now is not None else time.time()) * 1000)),
        secrets.token_hex(16),
    )
    return f"{issued}.{nonce}.{_enter_signature(token, issued, nonce)}"


class EnterCodes:
    """The codes this daemon already took. Kept in memory: a code from before it started is refused,
    because another run may have taken it."""

    def __init__(self, token: str, now: float | None = None) -> None:
        self._token = token
        self._since = int((now if now is not None else time.time()) * 1000)
        self._spent: dict[str, int] = {}
        self._lock = threading.Lock()

    def spend(self, code: str, now: float | None = None) -> bool:
        """Whether ``code`` is good, and then never again."""
        match = _ENTER_CODE.fullmatch(code)
        if match is None or not self._token:
            return False
        issued, nonce, signature = match.groups()
        if not same_secret(signature, _enter_signature(self._token, issued, nonce)):
            return False
        moment = int((now if now is not None else time.time()) * 1000)
        limit = moment - ENTER_SECONDS * 1000
        if not max(self._since, limit) <= int(issued) <= moment + _ENTER_SKEW_MS:
            return False
        with self._lock:
            self._spent = {seen: at for seen, at in self._spent.items() if at >= limit}
            if nonce in self._spent:
                return False
            self._spent[nonce] = int(issued)
        return True


async def _form_code(receive) -> str:
    """The `code` field of a small form; empty for anything else."""
    body = b""
    while True:
        message = await receive()
        if message["type"] != "http.request":
            return ""
        body += message.get("body", b"")
        if len(body) > _ENTER_MAX_BODY:
            return ""
        if not message.get("more_body"):
            break
    fields = urllib.parse.parse_qs(body.decode("ascii", "replace"))
    return fields.get("code", [""])[0]


def is_exempt(method: object, path: object) -> bool:
    """Does `PortToken` let this request through without its token? The three turn routes and the
    identity proof (`IDENTITY_ROUTE`, which reveals nothing the caller cannot compute from the token)."""
    return (method, path) in TURN_ROUTES or (method, path) == IDENTITY_ROUTE


def identity_proof(token: str, nonce: object) -> str | None:
    """The proof that this daemon holds `token`: HMAC-SHA256 of `ld-identity|v1|<nonce>` keyed with
    the token, in lower-case hex; ``None`` when `nonce` is not a valid nonce or there is no token.

    A listener that does not know the token cannot compute it, and the token never travels: the mod
    sends a fresh random nonce, checks the answer with the token it already has and only then adds
    `Authorization` to its requests. The domain prefix keeps this MAC from being a valid session
    signature (`_sign` signs `ld-session|v1|...`) or anything else keyed with the token.
    """
    if not token or not isinstance(nonce, str) or not _NONCE.fullmatch(nonce):
        return None
    message = f"{_IDENTITY_DOMAIN}{nonce}".encode("ascii")
    return hmac.new(token.encode("utf-8"), message, hashlib.sha256).hexdigest()


def same_secret(presented: str, expected: str) -> bool:
    """Constant-time comparison of two texts. Over UTF-8 bytes: `hmac.compare_digest` raises
    `TypeError` on a `str` with a non-ASCII character, and a header or cookie an outsider controls
    must end in a 401, never in a 500."""
    return hmac.compare_digest(presented.encode("utf-8"), expected.encode("utf-8"))


_LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


def _host_port(host: str | None) -> int | None:
    """Port of a `Host` header value, or ``None`` when it has none or is malformed."""
    if not isinstance(host, str) or not host:
        return None
    try:
        return urllib.parse.urlsplit("//" + host).port
    except ValueError:
        return None


def is_panel_origin(
    origin: str | None, host_header: str | None = None, panel_port: int | None = None
) -> bool:
    """Is `origin` one a page of the panel can have: `http://localhost`, `http://127.0.0.1` or
    `http://[::1]` on any port, or `https://<name>.ts.net` (`tailscale serve`)? ``None`` (no
    `Origin`, what a script or the CLI sends) is not judged here: the caller decides.

    Not «the same as `Host`»: a DNS-rebinding page has an `Origin` equal to its own `Host`.

    A local `http` origin must also be on the port of this request (`host_header`) or on
    `panel_port` (where the panel listens): a page on `http://localhost:3000` carries the cookie too
    (it is not isolated by port) but is not the panel. With neither given, the port is not judged.
    """
    if not isinstance(origin, str):
        return False
    try:
        parts = urllib.parse.urlsplit(origin)
        host = (parts.hostname or "").lower()
        _ = parts.port  # raises ValueError on a bad port
    except ValueError:
        return False
    if parts.username is not None or parts.password is not None:
        return False
    if parts.path not in ("", "/") or parts.query or parts.fragment:
        return False
    if parts.scheme == "http":
        if host not in _LOCAL_HOSTS:
            return False
        allowed = {p for p in (_host_port(host_header), panel_port) if p is not None}
        return not allowed or (parts.port or 80) in allowed
    if parts.scheme == "https":
        return host.endswith(".ts.net") and len(host) > len(".ts.net")
    return False


def _presented_token(header: str) -> str | None:
    """Extrae el token de una cabecera `Authorization`, o ``None`` si no lleva ninguno.

    Devolver ``None`` en vez de una cadena vacía es deliberado: «no trae credencial» y «trae una
    credencial vacía» son cosas distintas, y confundirlas dejaría pasar una petición sin nada si
    alguien configurase el token a vacío. El token vacío ya se descarta antes —sin token no hay
    middleware—, pero un dato que solo es seguro por lo que pasa en otro fichero no es seguro.
    """
    scheme, _, rest = header.partition(" ")
    rest = rest.strip()
    if not rest:
        return None

    scheme = scheme.lower()
    if scheme == "bearer":
        return rest
    if scheme == "basic":
        try:
            decoded = base64.b64decode(rest, validate=True).decode("utf-8")
        except (binascii.Error, ValueError, UnicodeDecodeError):
            # Basic mal formado es una credencial inválida, no un error del servidor: el 401 de
            # más abajo es la respuesta correcta y el navegador volverá a preguntar.
            return None
        _user, sep, password = decoded.partition(":")
        return password if sep else None
    return None


def _presented_bearer(header: str | None) -> str | None:
    """The Bearer token of the header, or `None`. Extensions' tokens only come this way: a browser
    would keep a Basic one and send it by itself."""
    scheme, _, rest = (header or "").partition(" ")
    return (rest.strip() or None) if scheme.lower() == "bearer" else None


def is_admin_request(scope) -> bool:
    """Did the port's gate let this request through as `admin`?"""
    identity = extensions.request_identity(scope)
    return identity is not None and identity.kind == extensions.ADMIN


def is_request_authorized(header: str | None, token: str) -> bool:
    """¿La cabecera `Authorization` presenta el token esperado?

    Se compara con :func:`same_secret` (``hmac.compare_digest``) y no con ``==``: la comparación de cadenas de
    Python corta en el primer byte distinto, y ese tiempo distinto es lo que permite adivinar un
    secreto byte a byte. Es barato ponerlo y caro descubrir que faltaba.
    """
    if not header:
        return False
    presented = _presented_token(header)
    if presented is None:
        return False
    return same_secret(presented, token)


def is_basic(header: str | None) -> bool:
    """¿La credencial vino por Basic, o sea desde un navegador?

    Solo a esas peticiones se les entrega sesión. Un cliente MCP o el CLI mandan Bearer en cada
    llamada y no tienen dónde guardar una cookie: darles una sería una cabecera que nadie lee y,
    peor, repartir un segundo secreto derivado a procesos que no lo necesitan.
    """
    return bool(header) and header.split(" ", 1)[0].lower() == "basic"


# --- Sesión del navegador ----------------------------------------------------


def _sign(token: str, expires: int) -> str:
    signature = hmac.new(
        token.encode("utf-8"), f"{_VERSION}|{expires}".encode(), hashlib.sha256
    ).digest()
    return base64.urlsafe_b64encode(signature).rstrip(b"=").decode("ascii")


def create_session(token: str, duration: int, now: float | None = None) -> str:
    """Valor de cookie que vale hasta ``ahora + duracion``."""
    expires = int(now if now is not None else time.time()) + int(duration)
    return f"{expires}.{_sign(token, expires)}"


def valid_session(value: str | None, token: str, now: float | None = None) -> int | None:
    """Instante de expiración de una sesión auténtica y viva, o ``None`` si no lo es.

    Devuelve la expiración en vez de un booleano porque quien llama necesita el dato para decidir
    si toca renovarla, y recalcularla fuera obligaría a parsear la cookie dos veces.

    La firma se comprueba **antes** que la caducidad: la expiración va dentro del mensaje firmado,
    así que hasta que la firma no cuadra ese número es texto que eligió quien mandó la petición.
    """
    if not value:
        return None
    raw_expires, sep, signature = value.partition(".")
    if not sep or not signature:
        return None
    try:
        expires = int(raw_expires)
    except ValueError:
        return None
    if not same_secret(signature, _sign(token, expires)):
        return None
    if expires <= (now if now is not None else time.time()):
        return None
    return expires


def _cookies(scope) -> dict[str, str]:
    """Las cookies de la petición. Tolera varias cabeceras `cookie` y valores con `=` dentro."""
    raw: list[str] = []
    for name, value in scope.get("headers") or ():
        if name == b"cookie":
            raw.append(value.decode("latin-1"))
    cookies: dict[str, str] = {}
    for chunk in ";".join(raw).split(";"):
        key, sep, content = chunk.partition("=")
        if sep:
            cookies[key.strip()] = content.strip()
    return cookies


def _set_cookie(value: str, duration: int) -> bytes:
    """La cabecera `Set-Cookie` de la sesión.

    Sin ``Secure`` a propósito, y no por descuido: el daemon habla HTTP plano incluso cuando el
    navegador está en HTTPS, porque quien pone el TLS es un proxy delante (`tailscale serve`). Con
    ``Secure`` la cookie seguiría funcionando ahí, pero rompería el acceso directo por
    `http://<ip>:9393`, que es un escenario que este proyecto soporta. En ese caso la cookie viaja
    en claro igual que viajaría el token en la cabecera Basic: no se pierde nada que se tuviera.

    ``SameSite=Lax`` frena a una página de OTRO sitio: no consigue que el navegador adjunte esta
    cookie a un `fetch`, un XHR ni un POST hacia el daemon. No frena a otra página del MISMO sitio:
    una cookie no se aísla por puerto, así que vale igual para `localhost:9393` que para cualquier
    otro puerto de `localhost`, y SameSite tampoco los distingue. Por eso las rutas que cambian
    algo con la cookie además miran `Origin` (`is_panel_origin`, p. ej. `POST /api/llamaswap/watch`).
    """
    return (f"{COOKIE}={value}; Max-Age={int(duration)}; Path=/; HttpOnly; SameSite=Lax").encode(
        "latin-1"
    )


async def _plain_answer(send, status: int, body: bytes, *headers: tuple[bytes, bytes]) -> None:
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [
                (b"content-type", b"text/plain; charset=utf-8"),
                (b"content-length", str(len(body)).encode("ascii")),
                *headers,
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})


async def _forbidden(send) -> None:
    await _plain_answer(
        send, 403, f"local-delegate: {i18n.t('extensions.http.forbidden')}\n".encode()
    )


def _core_routes(app: Any) -> Iterator[Any]:
    """The routes of `app`, going into what is mounted at its root (the panel under the MCP app)."""
    for route in getattr(app, "routes", None) or ():
        mounted = getattr(route, "app", None)
        if getattr(route, "path", None) == "" and getattr(mounted, "routes", None):
            yield from _core_routes(mounted)
        else:
            yield route


def _any_match(routes: Iterable[Any], scope) -> bool:
    """Does any of these routes own the path? A route with another method owns it too."""
    from starlette.routing import Match

    # A copy: some routers write into the scope they are asked about.
    return any(route.matches(dict(scope))[0] is not Match.NONE for route in routes)


class ExtensionRoutes:
    """Serves the web routes of the extensions next to the core's app (REQ-016, REQ-017 e).

    Each identity kind has an app of its own with only the routers that admit it, so what a kind can
    reach is what its app holds and no path check stands between it and the core. A path of the core
    is always the core's, whatever an extension registers.
    """

    def __init__(self, app, loaded: extensions.Loaded) -> None:
        self.app = app
        self._core = list(_core_routes(app))
        self._by_kind: dict[str, Any] = {}
        usable = [r for r in loaded.registry.web_routers if self._mounts(r, loaded)]
        for kind in extensions.KINDS:
            routers = [r.router for r in usable if kind in r.kinds]
            if routers:
                self._by_kind[kind] = self._build(routers)

    @staticmethod
    def _build(routers: Iterable[Any]) -> Any:
        from fastapi import FastAPI

        app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, redirect_slashes=False)
        for router in routers:
            app.include_router(router)
        return app

    def _mounts(self, web: extensions.WebRouter, loaded: extensions.Loaded) -> bool:
        try:
            self._build([web.router])
        except Exception as exc:
            loaded.mark_broken(web.extension, exc)
            return False
        return True

    def find(self, kind: str, scope) -> Any | None:
        """The app that serves this path to `kind`, or `None` if no extension does."""
        app = self._by_kind.get(kind)
        if app is None or not _any_match(app.router.routes, scope):
            return None
        return None if _any_match(self._core, scope) else app

    async def __call__(self, scope, receive, send) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        # No identity: the port has no gate, and then everyone is what the port token would be.
        identity = extensions.request_identity(scope) or extensions.PORT_IDENTITY
        found = self.find(identity.kind, scope)
        if found is not None:
            await found(scope, receive, send)
        elif identity.kind == extensions.ADMIN:
            await self.app(scope, receive, send)
        else:
            await _forbidden(send)


class PortToken:
    """Envuelve una app ASGI y exige el token —o una sesión suya— en todas sus rutas."""

    def __init__(
        self,
        app,
        token: str,
        duration: int = DEFAULT_DURATION,
        loaded: extensions.Loaded | None = None,
    ) -> None:
        self.app = app
        #: Empty when only the extensions raised the gate: then the port token and its session are
        #: not looked at (an empty key would sign a cookie anyone can make).
        self.token = token
        self.broken = loaded.broken if loaded is not None else []
        self.asks_extensions = loaded is not None and bool(loaded.registry.authenticators)
        self.strict = loaded is not None and loaded.gate_required
        # `duracion <= 0` desactiva la sesión y deja la puerta como estaba: solo cabecera. Es la
        # salida para quien prefiera que el navegador no guarde nada.
        self.duration = max(0, int(duration))
        self._codes = EnterCodes(token)

    async def _enter(self, receive, send) -> None:
        """`POST /api/enter`: the code for a session cookie, and on to the panel."""
        private = ((b"cache-control", b"no-store"), (b"referrer-policy", b"no-referrer"))
        if not (self.duration and self.token):
            text = i18n.t("panel.enter.sessions_off")
            await _plain_answer(send, 409, f"local-delegate: {text}\n".encode(), *private)
        elif not self._codes.spend(await _form_code(receive)):
            text = i18n.t("panel.enter.refused")
            await _plain_answer(send, 403, f"local-delegate: {text}\n".encode(), *private)
        else:
            cookie = _set_cookie(create_session(self.token, self.duration), self.duration)
            await _plain_answer(
                send, 303, b"", (b"location", b"/"), (b"set-cookie", cookie), *private
            )

    def _delivering_session(self, send, value: str):
        """`send` envuelto para colgar la cookie de la primera respuesta que salga."""

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                message = dict(message)
                message["headers"] = [
                    *(message.get("headers") or []),
                    (b"set-cookie", _set_cookie(value, self.duration)),
                ]
            await send(message)

        return send_wrapper

    async def __call__(self, scope, receive, send) -> None:
        # `lifespan` no es una petición: lo emite el servidor al arrancar y al parar, y filtrarlo
        # dejaría al server MCP sin arrancar su propio ciclo de vida. Cualquier tipo que no sea
        # `http` pasa de largo por la misma razón.
        if scope.get("type") == "websocket" and self.strict:
            # The core has none, and an extension's are not served: nothing to authenticate.
            await send({"type": "websocket.close", "code": 1008})
            return
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        if is_exempt(scope.get("method"), scope.get("path")):
            # Their own dependency checks the secret (and refuses Basic and the cookie).
            await self.app(scope, receive, send)
            return

        if (scope.get("method"), scope.get("path")) == ENTER_ROUTE:
            await self._enter(receive, send)
            return

        header = None
        for name, value in scope.get("headers") or ():
            if name == b"authorization":
                header = value.decode("latin-1")
                break

        now = time.time()

        if self.duration and self.token:
            expires = valid_session(_cookies(scope).get(COOKIE), self.token, now)
            if expires is not None:
                # Renovar solo cuando ya se gastó media vida, en vez de en cada respuesta: así una
                # sesión en uso no caduca nunca sin poner una `Set-Cookie` en cada carga de página.
                if expires - now < self.duration / 2:
                    send = self._delivering_session(send, create_session(self.token, self.duration))
                await self._serve(extensions.PORT_IDENTITY, scope, receive, send)
                return

        if self.token and is_request_authorized(header, self.token):
            if self.duration and is_basic(header):
                send = self._delivering_session(send, create_session(self.token, self.duration))
            await self._serve(extensions.PORT_IDENTITY, scope, receive, send)
            return

        failed: str | None = None
        presented = _presented_bearer(header) if self.asks_extensions else None
        if presented is not None:
            try:
                # In a thread: an authenticator may read a file or a database, and this loop also
                # serves `/mcp`.
                identity = await anyio.to_thread.run_sync(extensions.authenticate, presented)
            except extensions.Refused as refused:
                identity, failed = None, refused.extension
            if identity is not None:
                await self._serve(identity, scope, receive, send)
                return

        if self.strict and (failed is not None or self.broken):
            await self._reject_naming(failed, send)
            return

        # Lo que hace que el navegador pregunte en vez de enseñar un 401 pelado.
        body = f"local-delegate: {i18n.t('panel.token.missing')}\n".encode()
        await _plain_answer(send, 401, body, (b"www-authenticate", _REALM.encode("ascii")))

    async def _serve(self, identity: extensions.Identity, scope, receive, send) -> None:
        """Hands an authenticated request over: `admin` to the app, the rest only to their routes."""
        scope = {**scope, extensions.IDENTITY_SCOPE_KEY: identity}
        if identity.kind != extensions.ADMIN and not isinstance(self.app, ExtensionRoutes):
            await _forbidden(send)
            return
        await self.app(scope, receive, send)

    async def _reject_naming(self, failed: str | None, send) -> None:
        """A 401 that names the extension at fault, never its error (that is for `doctor`)."""
        if failed is not None:
            text = i18n.t("extensions.http.authenticator_failed", extension=failed)
        else:
            text = i18n.t("extensions.http.broken", extensions=", ".join(self.broken))
        challenge = _REALM if self.token else _BEARER_REALM
        await _plain_answer(
            send,
            401,
            f"local-delegate: {text}\n".encode(),
            (b"www-authenticate", challenge.encode("ascii")),
        )


def refuses_to_listen(host: str, token: str) -> bool:
    """Beyond this machine nothing listens without a port token: whoever reaches the port runs the
    tools with the backend credential and reads files through them. It does not take an extension
    to ask for it, and there is no switch to turn it off. Loopback stays open without a token."""
    return not config.listens_on_loopback(host) and not token


def protect(app, token: str, duration: int = DEFAULT_DURATION):
    """Devuelve la app protegida, o la misma app si no hay token que exigir.

    Se decide aquí y no en quien llama para que exista **un solo** sitio donde se responde «¿este
    puerto está protegido?». Sin token, la app vuelve tal cual: quien no configura nada no paga ni
    una comparación por petición.

    Lo mismo vale sin extensiones. With them, their routes go inside the gate, and an authenticator
    or a broken extension raises the gate with no token too (REQ-017 a).
    """
    loaded = extensions.load()
    if loaded.registry.web_routers:
        app = ExtensionRoutes(app, loaded)  # may mark an extension broken: before the gate
    if token or loaded.gate_required:
        return PortToken(app, token, duration, loaded)
    return app
