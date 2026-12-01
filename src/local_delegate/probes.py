"""probes.py — lo que ``doctor`` y ``checks`` preguntan al sistema: versiones y backend.

Las versiones instaladas de ``llama-server`` (llama.cpp) y ``llama-swap`` frente a las probadas
con esta release (``RECOMMENDED_VERSIONS``), la consulta opcional a GitHub (``--online``) y las
dos sondas del backend (``backend_probe`` y ``backend_requires_key``).

Es un módulo hoja respecto a sus dos clientes: no importa ni ``checks`` ni ``doctor``. Antes
vivía dentro de ``doctor``, y como ``checks`` necesitaba estas sondas y ``doctor`` necesita el
registro de ``checks``, los dos módulos se importaban entre sí (``py/cyclic-import``). Es el
mismo arreglo que sacó la versión a ``version.py`` para romper el ciclo ``cli``/``server``.

Todo es best-effort y de solo lectura: cualquier binario ausente, salida inesperada o fallo de
red degrada a un aviso y nunca lanza. No requiere el extra ``[llamaswap]``: la ruta de
``llama-server`` se saca del ``config.yaml`` con una lectura de texto (sin pyyaml).
"""

from __future__ import annotations

import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

from . import autostart, config, failures, i18n

# --- Fuente de verdad de versiones probadas ----------------------------------------------
# Versiones del backend verificadas en vivo con esta release de local-delegate. La doc
# (docs/wiki/Backend-versions.md) las referencia desde aquí para no divergir.
RECOMMENDED_VERSIONS: dict[str, str] = {
    # llama-swap probado 2026-09-15 en RTX 5060 (Blackwell/sm_120) con runtime CUDA 13.3 (F3,
    # tarea 22). llama.cpp b12845 desde 2026-11-29 (SDD code-role-inkling): el modelo por defecto
    # de `code`, Inkling 2 Mini, necesita b12828 o posterior.
    "llama-server": "b12845",
    "llama-swap": "v255",
}

# Repos de GitHub para el chequeo opcional --online.
_GITHUB_REPOS: dict[str, str] = {
    "llama-server": "ggml-org/llama.cpp",
    "llama-swap": "mostlygeek/llama-swap",
}
_RISK_TERMS = re.compile(
    r"\b(deadlock|hang|freeze|crash|regression|oom|cuda|windows|ttl|unload|corrupt|security)\b",
    re.IGNORECASE,
)

# Una rolling release nueva no se promueve directamente. Primero debe acumular este tiempo sin
# una regresión relevante y después pasar el canary local.
MIN_RELEASE_SOAK_DAYS = 7

_CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


def _vnum(version: str | None) -> int | None:
    """Extrae el número de una versión ('v238' -> 238, 'b9925' -> 9925). None si no hay."""
    if not version:
        return None
    m = re.search(r"(\d+)", version)
    return int(m.group(1)) if m else None


def _run_version(exe: str) -> str | None:
    """Corre ``<exe> --version`` y devuelve stdout+stderr. None si el binario no está o falla.

    Un nombre suelto (``llama-server`` en el ``cmd`` del config.yaml) se resuelve en las carpetas
    absolutas del PATH y nunca en el directorio actual; una ruta relativa no se ejecuta.
    """
    if not Path(exe).is_absolute():
        resolved = autostart.which_absolute(exe)
        if resolved is None:
            return None
        exe = resolved
    try:
        out = subprocess.run(
            [exe, "--version"],
            capture_output=True,
            text=True,
            timeout=10,
            creationflags=_CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return (out.stdout or "") + (out.stderr or "")


def detect_llamaswap_version() -> str | None:
    """Versión instalada de llama-swap ('v238'), vía LLAMASWAP_EXE o el PATH. None si no se pudo."""
    exe = autostart._find_exe()
    if not exe:
        return None
    text = _run_version(exe)
    if not text:
        return None
    m = re.search(r"\bv(\d+)\b", text)
    return f"v{m.group(1)}" if m else None


def _llamaserver_exe_from_config(config_path: Path) -> str | None:
    """Ruta del binario de llama-server sacada del primer ``cmd`` del config.yaml (lectura de texto).

    No usa pyyaml a propósito: así el doctor funciona sin el extra [llamaswap]. Robusto con rutas
    Windows ('D:\\...\\llama-server.exe') y POSIX ('/usr/bin/llama-server').
    """
    try:
        raw = config_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    for cmd in _cmd_texts(raw):
        m = re.search(r"""[^\s'"]*llama-server(?:\.exe)?""", cmd)
        if m:
            return m.group(0)
    return None


def _cmd_texts(raw: str) -> list[str]:
    """Text of each ``cmd:`` value (inline or block scalar), in file order.

    Looking only inside ``cmd`` keeps a mention in a comment, a name or ``cmdStop`` from being
    taken as the binary.
    """
    lines = raw.splitlines()
    texts: list[str] = []
    for i, line in enumerate(lines):
        m = re.match(r"^(\s*)(?:-\s+)?cmd:\s*(.*)$", line)
        if not m:
            continue
        indent = len(m.group(1))
        parts = [m.group(2)]
        for nxt in lines[i + 1 :]:
            if nxt.strip() and len(nxt) - len(nxt.lstrip()) <= indent:
                break
            parts.append(nxt)
        texts.append("\n".join(parts))
    return texts


def detect_llamaserver_version(config_path: Path | None) -> tuple[str | None, str | None]:
    """Versión instalada de llama-server ('b9925') a partir del config.yaml.

    Devuelve (version, motivo_fallo). Si version es None, motivo_fallo explica por qué (sin
    config, sin ruta en el cmd, binario ausente…) para que el doctor lo muestre.
    """
    if not config_path:
        return None, i18n.t("doctor.probe.version.no_config")
    if not config_path.is_file():
        return None, i18n.t("doctor.probe.version.config_not_found", path=config_path)
    exe = _llamaserver_exe_from_config(config_path)
    if not exe:
        return None, i18n.t("doctor.probe.version.no_exe")
    text = _run_version(exe)
    if not text:
        return None, i18n.t("doctor.probe.version.cannot_run", exe=exe)
    # Dos formatos: el viejo `version: 9925 (ed8c26150)` y, desde que llama.cpp numera en semver,
    # `version: 0.4.0-dev (build 10909, commit ...)`. Con el primero solo, el segundo daba "b0" sin
    # avisar. El viejo exige el paréntesis tras el número para que un semver no cuele.
    m = re.search(r"\bbuild\s+(\d+)", text) or re.search(r"version:\s*(\d+)\s*\(", text)
    if not m:
        return None, i18n.t("doctor.probe.version.unexpected_output", exe=exe)
    return f"b{m.group(1)}", None


def latest_github_info(component: str) -> dict[str, str] | None:
    """Metadatos de la última release de GitHub. Best-effort y sin autenticación requerida."""
    repo = _GITHUB_REPOS.get(component)
    if not repo:
        return None
    try:
        import httpx2

        with httpx2.Client(timeout=5.0, trust_env=False) as c:
            r = c.get(f"https://api.github.com/repos/{repo}/releases/latest")
            r.raise_for_status()
            data = r.json()
            tag = data.get("tag_name")
            if not isinstance(tag, str):
                return None
            return {
                "tag": tag,
                "published_at": str(data.get("published_at") or ""),
                "url": str(data.get("html_url") or ""),
            }
    except Exception:
        return None


def latest_github(component: str) -> str | None:
    """Último tag publicado; wrapper conservado para consumidores anteriores."""
    info = latest_github_info(component)
    return info["tag"] if info else None


def _select_relevant_issues(items: list[dict], limit: int = 3) -> list[dict[str, str | int]]:
    """Filtra issues recientes por señales de riesgo; excluye pull requests."""
    result: list[dict[str, str | int]] = []
    for item in items:
        if "pull_request" in item:
            continue
        title = str(item.get("title") or "")
        # El cuerpo de issues de feature suele mencionar plataformas o fallos hipotéticos y genera
        # demasiados falsos positivos. El título es una señal deliberadamente conservadora.
        if not _RISK_TERMS.search(title):
            continue
        result.append(
            {
                "number": int(item.get("number") or 0),
                "title": title,
                "url": str(item.get("html_url") or ""),
            }
        )
        if len(result) >= limit:
            break
    return result


def recent_relevant_issues(component: str) -> list[dict[str, str | int]]:
    """Issues abiertos y recientes que ameritan revisión antes de un canary. Best-effort."""
    repo = _GITHUB_REPOS.get(component)
    if not repo:
        return []
    try:
        import httpx2

        with httpx2.Client(timeout=5.0, trust_env=False) as client:
            response = client.get(
                f"https://api.github.com/repos/{repo}/issues",
                params={"state": "open", "sort": "updated", "direction": "desc", "per_page": 30},
            )
            response.raise_for_status()
            data = response.json()
            return _select_relevant_issues(data if isinstance(data, list) else [])
    except Exception:
        return []


def _release_age_days(published_at: str, now: datetime | None = None) -> int | None:
    """Edad completa de una release ISO-8601; None ante una fecha ausente o inválida."""
    if not published_at:
        return None
    try:
        published = datetime.fromisoformat(published_at)
    except ValueError:
        return None
    current = now or datetime.now(UTC)
    if published.tzinfo is None:
        published = published.replace(tzinfo=UTC)
    return max(0, (current - published).days)


def _compare_line(component: str, installed: str | None, online: bool) -> tuple[str, bool]:
    """Arma la línea de estado de un componente y si cuenta como warning.

    Devuelve (línea, es_warning). WARN si la instalada es más vieja que la probada.
    """
    recommended = RECOMMENDED_VERSIONS[component]
    inst_n, rec_n = _vnum(installed), _vnum(recommended)
    release = latest_github_info(component) if online else None
    latest = release["tag"] if release else None
    lat_n = _vnum(latest)

    extra = ""
    if latest:
        if lat_n is not None and rec_n is not None and lat_n > rec_n:
            age = _release_age_days(release.get("published_at", "")) if release else None
            if age is None:
                gate = i18n.t("doctor.probe.version.age_unknown")
            elif age < MIN_RELEASE_SOAK_DAYS:
                gate = i18n.t("doctor.probe.version.hold", age=age, minimum=MIN_RELEASE_SOAK_DAYS)
            else:
                gate = i18n.t("doctor.probe.version.candidate", age=age)
            extra = i18n.t("doctor.probe.version.latest_newer", latest=latest, gate=gate)
        else:
            extra = i18n.t("doctor.probe.version.latest", latest=latest)

    if installed is None:
        # El prefijo `[..] componente:` es de máquina: `checks._version_result` lo quita.
        text = i18n.t(
            "doctor.probe.version.not_detected_line", recommended=recommended, extra=extra
        )
        return f"[ -- ] {component}: {text}", False
    if inst_n is not None and rec_n is not None and inst_n < rec_n:
        text = i18n.t(
            "doctor.probe.version.older", installed=installed, recommended=recommended, extra=extra
        )
        return f"[WARN] {component}: {text}", True
    if inst_n is not None and rec_n is not None and inst_n > rec_n:
        text = i18n.t(
            "doctor.probe.version.newer", installed=installed, recommended=recommended, extra=extra
        )
        return f"[ OK ] {component}: {text}", False
    text = i18n.t("doctor.probe.version.tested", installed=installed, extra=extra)
    return f"[ OK ] {component}: {text}", False


def _backend_up() -> bool:
    """True si el endpoint OpenAI-compatible responde a /models (best-effort)."""
    return backend_probe()[0]


def backend_probe() -> failures.BackendView:
    """Lo que ve ESTA consola del backend, con su causa (REQ-016). Fuente: `"direct"`.

    Un 401 significa que el backend **está arriba** y que falta la key en este entorno, no que
    esté caído. Confundirlos manda a arrancar un servicio que ya está corriendo, y ese falso
    diagnóstico se dio de verdad: con la key sin cargar, `doctor` decía CAÍDO sobre un
    llama-swap vivo y sirviendo. El texto y la causa salen de `failures`, como en el daemon, y el
    plazo es el de todo sondeo de estado (REQ-013).
    """
    # El host real SIN puerto, como pide la regla 7 del clasificador (ver `server`).
    loopback = config._is_loopback_host(config._split_host_port(config.BASE_URL)[0])
    host = config.backend_host()
    endpoint = f"{config.BASE_URL}/models"
    try:
        import httpx2

        timeout = httpx2.Timeout(config.PROBE_READ_TIMEOUT, connect=config.PROBE_CONNECT_TIMEOUT)
        with httpx2.Client(timeout=timeout, trust_env=False) as c:
            response = c.get(endpoint, headers=config.backend_headers())
    except Exception as exc:
        cause = failures.connection_cause(exc, loopback=loopback)
        text = failures.detail(cause, host=host, endpoint=endpoint, exception=exc)
        return failures.BackendView(False, text, cause.value, "direct")
    if response.is_success:
        # The ids are for `service.role_models`; a body that is not the list leaves them unknown
        # and the health as it always was (a 2xx is enough for `service.backend`).
        try:
            body = response.json()
        except ValueError:
            body = None
        ids = failures.model_ids(body.get("data") if isinstance(body, dict) else None)
        return failures.BackendView(True, "", None, "direct", ids)
    cause = failures.connection_cause(response.status_code, loopback=loopback)
    text = failures.detail(cause, host=host, status=response.status_code)
    return failures.BackendView(False, text, cause.value, "direct")


def backend_requires_key() -> tuple[bool | None, str]:
    """(¿el backend exige credencial?, motivo si no se pudo saber).

    Se pregunta **sin** cabecera de autorización a propósito, y esa es toda la utilidad de la
    función: es la única forma de saber qué se va a encontrar un proceso que no lleva la key. Y
    hay uno que importa mucho, el MCP en modo ``stdio`` que lanza el cliente: hereda el entorno de
    Claude Code, no el del lanzador del daemon, que es quien tiene el secreto en Windows (DPAPI).

    Se separa de :func:`backend_probe` en vez de ampliarla porque responden a preguntas distintas
    —«¿está sano para mí?» y «¿está abierto para quien no lleva credencial?»— y mezclarlas dejaría
    un booleano cuyo significado depende del entorno de quien pregunte.
    """
    try:
        import httpx2

        with httpx2.Client(timeout=2.0, trust_env=False) as c:
            response = c.get(f"{config.BASE_URL}/models")
    except Exception as exc:
        return None, i18n.t("doctor.probe.backend_key.cannot_ask", error=type(exc).__name__)
    if response.status_code in (401, 403):
        return True, ""
    if response.is_success:
        return False, ""
    # Ni 2xx ni 401/403: el backend contesta otra cosa. Eso no dice nada sobre la credencial, y
    # decidirlo por descarte sería inventar el dato que falta.
    return None, i18n.t("doctor.probe.backend_key.http", code=response.status_code)
