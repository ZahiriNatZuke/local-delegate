"""setup.py - `setup --detect` and the all-local path with pinned, verified downloads (REQ-035).

`detect` is read-only: it looks at RAM, GPU/VRAM and the operating system, at the backends already
installed and at the ports, and proposes a profile from the table in `resources/setup/profiles.json`
(all local by VRAM tier, or an API, or a rented GPU). Nothing is changed.

`run_local` chains the pinned downloads (llama.cpp, llama-swap, the models), the llama-swap config,
`init-llamaswap`, the port token, `service install`, `install`, `doctor` and one real call. It can be resumed:
a finished step is recorded in a state file and a half-downloaded file continues where it stopped.
Every artifact has a fixed URL and a SHA-256 in the profiles file; a hash that does not match
(or one still marked pending) is refused and what was downloaded is deleted.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import re
import shutil
import socket
import subprocess
import sys
import tarfile
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, field
from importlib.resources import files
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from . import autostart, hardware
from .i18n import t

#: A "16 GB" card reports 15.9: a tier is reached with this much to spare.
VRAM_SLACK_GB = 0.6
MIN_LOCAL_VRAM_GB = 8
CHUNK = 1 << 20
TIMEOUT_S = 30.0


def _open(req: urllib.request.Request | str, timeout: float):
    """`urlopen` without the environment's proxy (T87): a proxy must not see the requests."""
    return urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=timeout)


_SHA256 = re.compile(r"^[0-9a-f]{64}$")
STATE_FILE = "setup-state.json"
KIND_LOCAL, KIND_API = "local", "api"


class SetupError(Exception):
    """A step failed; the message is already user-facing."""


class HashMismatch(SetupError):
    pass


class PendingHash(SetupError):
    pass


def load_profiles() -> dict:
    text = files("local_delegate").joinpath("resources/setup/profiles.json").read_text("utf-8")
    return json.loads(text)


def pending_artifacts(profiles: dict) -> list[str]:
    """Names of every artifact whose SHA-256 is not a real hash yet (release gate)."""
    bad: list[str] = []
    for section in ("llama_cpp", "llama_swap"):
        for os_name, asset in profiles[section]["assets"].items():
            if not _SHA256.match(str(asset["sha256"])):
                bad.append(f"{section}.{os_name}")
        for os_name, extras in profiles[section].get("extra_assets", {}).items():
            for asset in extras:
                if not _SHA256.match(str(asset["sha256"])):
                    bad.append(f"{section}.{os_name}.{asset['filename']}")
    for name, asset in profiles["models"].items():
        if not _SHA256.match(str(asset["sha256"])):
            bad.append(f"models.{name}")
    return bad


# ---------------------------------------------------------------- detect


@dataclass(frozen=True)
class Recommendation:
    kind: str  # KIND_LOCAL or KIND_API
    tier: int | None  # VRAM tier of the local profile
    reasons: tuple[str, ...] = ()  # catalog keys, one per line
    rented_gpu: bool = False  # also worth a look: a rented GPU


def pick_tier(vram_gb: float, ram_gb: float | None, profiles: dict) -> int | None:
    """The biggest tier that fits the VRAM (and the RAM the tier needs), or None."""
    best: int | None = None
    for key, tier in profiles["tiers"].items():
        if vram_gb + VRAM_SLACK_GB < tier["min_vram_gb"]:
            continue
        if ram_gb is not None and ram_gb + 1 < tier["min_ram_gb"]:
            continue
        best = max(best or 0, int(key))
    return best


def recommend(hw: hardware.Hardware, profiles: dict) -> Recommendation:
    tier = pick_tier(hw.best_vram_gb, hw.ram_gb, profiles) if hw.gpus else None
    if tier is not None:
        return Recommendation(KIND_LOCAL, tier, ("setup.reason.fits",))
    if not hw.gpus:
        return Recommendation(KIND_API, None, ("setup.reason.no_gpu",), rented_gpu=True)
    if hw.best_vram_gb + VRAM_SLACK_GB < MIN_LOCAL_VRAM_GB:
        return Recommendation(KIND_API, None, ("setup.reason.small_vram",), rented_gpu=True)
    return Recommendation(KIND_API, None, ("setup.reason.small_ram",), rented_gpu=True)


def port_in_use(port: int, host: str = "127.0.0.1") -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


@dataclass(frozen=True)
class Detection:
    hw: hardware.Hardware
    backends: dict[str, str | None]  # executable name -> path or None
    ports: dict[int, bool]  # port -> in use
    recommendation: Recommendation


def _backend_port(base_url: str) -> int:
    return urlsplit(base_url).port or 80


def detect(
    *,
    hw: hardware.Hardware | None = None,
    which: Callable[[str], str | None] = shutil.which,
    port_check: Callable[[int], bool] = port_in_use,
    ports: tuple[int, ...] | None = None,
    profiles: dict | None = None,
) -> Detection:
    """Read-only: nothing is created, installed or changed."""
    from . import config

    profiles = profiles or load_profiles()
    hw = hw or hardware.detect()
    backends = {name: which(name) for name in ("llama-server", "llama-swap")}
    watch = ports if ports is not None else (config.WEB_PORT, _backend_port(config.BASE_URL))
    return Detection(
        hw=hw,
        backends=backends,
        ports={p: port_check(p) for p in watch},
        recommendation=recommend(hw, profiles),
    )


def detection_json(d: Detection) -> dict:
    return {
        "os": d.hw.os,
        "ram_gb": d.hw.ram_gb,
        "gpus": [{"name": g.name, "vram_gb": g.vram_gb, "unified": g.unified} for g in d.hw.gpus],
        "backends": d.backends,
        "ports": {str(p): used for p, used in d.ports.items()},
        "recommendation": {
            "kind": d.recommendation.kind,
            "tier": d.recommendation.tier,
            "rented_gpu": d.recommendation.rented_gpu,
        },
    }


def detection_text(d: Detection) -> str:
    unknown = t("setup.detect.unknown")
    lines = [t("setup.detect.title"), ""]
    lines.append(t("setup.detect.os", os=d.hw.os))
    lines.append(t("setup.detect.ram", ram=f"{d.hw.ram_gb:g}" if d.hw.ram_gb else unknown))
    if d.hw.gpus:
        for g in d.hw.gpus:
            lines.append(t("setup.detect.gpu", name=g.name, vram=f"{g.vram_gb:g}"))
    else:
        lines.append(t("setup.detect.no_gpu"))
    for name, path in d.backends.items():
        lines.append(t("setup.detect.backend", name=name, path=path or t("setup.detect.absent")))
    for port, used in d.ports.items():
        state = t("setup.detect.port_used") if used else t("setup.detect.port_free")
        lines.append(t("setup.detect.port", port=port, state=state))
    rec = d.recommendation
    lines.append("")
    if rec.kind == KIND_LOCAL:
        lines.append(t("setup.detect.recommend_local", tier=rec.tier))
        lines.append(t("setup.detect.next_local"))
    else:
        lines.append(t("setup.detect.recommend_api"))
        lines.append(t("setup.detect.next_api"))
    lines.extend(t(key) for key in rec.reasons)
    if rec.rented_gpu:
        lines.append(t("setup.detect.rented_gpu"))
    lines.append(t("setup.detect.read_only"))
    return "\n".join(lines)


# ---------------------------------------------------------------- download

Opener = Callable[..., Any]


def _check_url(url: str) -> None:
    parts = urlsplit(url)
    loopback = parts.hostname in ("127.0.0.1", "localhost", "::1")
    if parts.scheme != "https" and not (parts.scheme == "http" and loopback):
        raise SetupError(t("setup.error.insecure_url", url=url))


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(CHUNK):
            h.update(chunk)
    return h.hexdigest()


def download_verified(url: str, dest: Path, sha256: str, *, opener: Opener | None = None) -> Path:
    """Download `url` to `dest`, resuming a `.part` file, and keep it only if the hash matches.

    A pending or malformed hash is refused before any byte is fetched. A wrong hash deletes the
    partial and the final file and raises `HashMismatch`.
    """
    expected = sha256.lower()
    if not _SHA256.match(expected):
        raise PendingHash(t("setup.error.pending_hash", name=dest.name))
    _check_url(url)
    if dest.exists():
        if sha256_of(dest) == expected:
            return dest
        dest.unlink()
    open_url = opener or (lambda req: _open(req, TIMEOUT_S))
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    have = part.stat().st_size if part.exists() else 0
    headers = {"User-Agent": "local-delegate-setup"}
    if have:
        headers["Range"] = f"bytes={have}-"
    try:
        resp = open_url(urllib.request.Request(url, headers=headers))
        with resp:  # type: ignore[attr-defined]
            status = getattr(resp, "status", 200)
            mode = "ab" if have and status == 206 else "wb"
            headers_in = getattr(resp, "headers", None)
            announced = headers_in.get("Content-Length") if headers_in is not None else None
            received = 0
            with part.open(mode) as out:
                try:
                    while chunk := resp.read(CHUNK):  # type: ignore[attr-defined]
                        out.write(chunk)
                        received += len(chunk)
                except http.client.IncompleteRead as exc:
                    out.write(exc.partial)  # keep what arrived: the next run resumes from it
                    raise
            if announced is not None and received < int(announced):
                # A connection cut short is not a wrong hash: keep the partial and resume later.
                raise SetupError(t("setup.error.download", url=url, reason="incomplete"))
    except urllib.error.HTTPError as exc:
        if not (exc.code == 416 and have):  # 416 with a partial = it was already complete
            raise SetupError(t("setup.error.download", url=url, reason=str(exc))) from exc
    except (OSError, urllib.error.URLError, http.client.HTTPException) as exc:
        # The partial stays: the next run resumes from it.
        raise SetupError(t("setup.error.download", url=url, reason=str(exc))) from exc
    if sha256_of(part) != expected:
        part.unlink(missing_ok=True)
        dest.unlink(missing_ok=True)
        raise HashMismatch(t("setup.error.hash_mismatch", name=dest.name))
    part.replace(dest)
    return dest


def extract_archive(archive: Path, target: Path) -> None:
    """Unpack a zip or tar.gz without letting a member escape `target`."""
    target.mkdir(parents=True, exist_ok=True)
    root = target.resolve()

    def safe(name: str) -> None:
        out = (target / name).resolve()
        if out != root and root not in out.parents:
            raise SetupError(t("setup.error.unsafe_member", name=name))

    if archive.suffix == ".zip":
        with zipfile.ZipFile(archive) as z:
            for member in z.namelist():
                safe(member)
            z.extractall(target)
    else:
        with tarfile.open(archive) as tf:
            members = tf.getmembers()
            for member in members:
                safe(member.name)
                # Only plain files and folders: links, devices and FIFOs are refused.
                if not (member.isfile() or member.isdir()):
                    raise SetupError(t("setup.error.unsafe_member", name=member.name))
            # T91, H10: `filter=` exists from Python 3.11.4 (3.11.0-3.11.3 raise TypeError). Without
            # it the members were already checked above; the setuid/setgid/sticky bits and
            # group/other write are dropped by hand, as the "data" filter does.
            if hasattr(tarfile, "data_filter"):
                tf.extractall(target, filter="data")
            else:
                for member in members:
                    member.mode &= 0o755
                tf.extractall(target, members=members)


# ---------------------------------------------------------------- the all-local chain

Runner = Callable[[list[str]], int]


def _default_runner(argv: list[str]) -> int:
    return subprocess.run(autostart.resolve_argv(argv), check=False).returncode


def quiet_runner(argv: list[str]) -> int:
    """Like the default one, with what the program prints sent to wherever `print` goes now: whoever
    asked for data on the standard output gets nothing else there."""
    done = subprocess.run(
        autostart.resolve_argv(argv),
        check=False,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    print(done.stdout, end="")
    return done.returncode


@dataclass
class LocalOptions:
    directory: Path
    tier: int | None = None
    os_name: str | None = None
    dry_run: bool = False
    opener: Opener | None = None
    runner: Runner = _default_runner
    call: Callable[[], bool] | None = None  # the real call; injectable
    profiles: dict | None = None
    hw: hardware.Hardware | None = None
    say: Callable[[str], None] = print
    steps_done: list[str] = field(default_factory=list)
    #: Stop once the backend is ready to run: the clients and the service are somebody else's part
    #: (`setup_engine`).
    only_models: bool = False


def _load_state(directory: Path) -> set[str]:
    try:
        return set(json.loads((directory / STATE_FILE).read_text("utf-8"))["done"])
    except (OSError, ValueError, KeyError, TypeError):
        return set()


def _save_state(directory: Path, done: set[str]) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / STATE_FILE).write_text(json.dumps({"done": sorted(done)}) + "\n", "utf-8")


def plan_artifacts(
    profiles: dict, tier: int, os_name: str, *, nvidia: bool = True
) -> list[tuple[str, dict, Path]]:
    """(name, asset, relative destination) for everything the tier needs, in download order.

    A section can carry `extra_assets` per system (a list): they are unpacked next to the main
    asset. On Windows these are the CUDA runtime DLLs, only needed with an NVIDIA GPU."""
    out: list[tuple[str, dict, Path]] = []
    for section, folder in (("llama_cpp", "llama.cpp"), ("llama_swap", "llama-swap")):
        data = profiles[section]
        asset = data["assets"].get(os_name)
        if asset is None:
            raise SetupError(t("setup.error.no_asset", name=section, os=os_name))
        out.append((section, asset, Path(folder) / data["version"] / asset["filename"]))
        if os_name == "windows" and not nvidia:
            continue
        for extra in data.get("extra_assets", {}).get(os_name, []):
            out.append(
                (
                    f"{section}-{extra['filename']}",
                    extra,
                    Path(folder) / data["version"] / extra["filename"],
                )
            )
    seen: set[str] = set()
    for role in profiles["tiers"][str(tier)]["roles"].values():
        for key in role.get("files") or [role["model"]]:
            if key in seen:
                continue
            seen.add(key)
            base = key.removesuffix("-mmproj")
            asset = profiles["models"][key]
            out.append((key, asset, Path("models") / base / asset["filename"]))
    return out


def _find(directory: Path, name: str) -> Path | None:
    for path in sorted(directory.rglob(name)):
        if path.is_file():
            return path
    return None


# Server flags of the reference config (llama-swap on the author's PC, llama.cpp b12845).
_FLAGS_SMALL = ("--jinja", "--reasoning", "off")
_FLAGS_BIG = (
    *("--batch-size", "2048", "--ubatch-size", "2048", "--jinja", "--reasoning", "off"),
    *("--load-mode", "mmap", "--cache-ram", "1024", "-np", "1"),
)
# Inkling 2 Mini is a reasoning model: no `--reasoning off`; the budget is the server's safety net.
_FLAGS_REASONING = {
    "inkling2-mini": (
        *("-fa", "on", "-np", "1", "--jinja", "--load-mode", "none"),
        *("--reasoning-format", "deepseek", "--reasoning-effort", "minimal"),
        *("--reasoning-budget", "4096", "--temp", "1.0", "--top-p", "1.0"),
        *("--top-k", "0", "--min-p", "0.0"),
    )
}


def _server_flags(model_id: str, role_name: str) -> str:
    if model_id in _FLAGS_REASONING:
        return " ".join(_FLAGS_REASONING[model_id])
    return " ".join(_FLAGS_SMALL if role_name == "mechanical" else _FLAGS_BIG)


def _swap_models(
    profiles: dict, tier: int, server: str, path_of: Callable[[str, str], str]
) -> dict:
    """`{model: {"cmd": ...}}` of the tier, with the reference flags (one per model).

    The same flags for the local config and for `setup --serve` (T91, H4): only the server path
    and where the model files live change. `path_of(model_id, filename)` gives a file's path.
    """
    models: dict[str, dict] = {}
    for role_name, role in profiles["tiers"][str(tier)]["roles"].items():
        mid = role["model"]
        if mid in models:
            continue
        cmd = (
            f"{server} --port ${{PORT}} --host 127.0.0.1 "
            f"--model {path_of(mid, profiles['models'][mid]['filename'])} --fit off -ngl 99"
        )
        if role.get("n_cpu_moe"):
            cmd += f" -ncmoe {role['n_cpu_moe']}"
        cmd += f" --ctx-size {role['ctx_size']} {_server_flags(mid, role_name)}"
        for extra in role.get("files") or []:
            if extra.endswith("-mmproj"):
                cmd += f" --mmproj {path_of(mid, profiles['models'][extra]['filename'])}"
        models[mid] = {"cmd": cmd}
    for mid, names in _role_aliases(profiles, tier).items():
        models[mid]["aliases"] = names
    return models


def _role_aliases(profiles: dict, tier: int) -> dict[str, list[str]]:
    """The ids the client asks for by default (`config.MODEL_*`) that this tier does not serve.

    A small tier has no model with those ids (T37): its `long` and `code` run on the best model it
    has, so llama-swap answers the default id with it through an alias, and `doctor` finds every
    text role served. `vision` gets none: without an image model the role is unavailable (and
    optional for `doctor`), not pointed at a text model that cannot read an image.
    """
    from . import config

    roles = profiles["tiers"][str(tier)]["roles"]
    served = {role["model"] for role in roles.values()}
    wanted = {
        "long": config.MODEL_LONG,
        "code": config.MODEL_CODE,
        "mechanical": config.MODEL_MECHANICAL,
    }
    out: dict[str, list[str]] = {}
    for role_name, default in wanted.items():
        if default in served:
            continue
        # The tier's own model of the role, else the next best: long, then mechanical.
        chosen = roles.get(role_name) or roles.get("long") or roles["mechanical"]
        out.setdefault(chosen["model"], []).append(default)
    return out


def has_vision(profiles: dict, tier: int) -> bool:
    """The tier serves a vision model (the others leave `local_describe_image` unavailable)."""
    return "vision" in profiles["tiers"][str(tier)]["roles"]


def write_swap_config(profiles: dict, tier: int, directory: Path, server: Path) -> Path:
    """The llama-swap config of the tier, one model per role (several roles can share one)."""
    from . import llamaswap_config as lc

    models = _swap_models(
        profiles, tier, str(server), lambda mid, name: str(directory / "models" / mid / name)
    )
    path = directory / "llama-swap" / "config.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    lc.dump_config({"includeAliasesInList": True, "models": models}, path)
    return path


def run_local(opts: LocalOptions) -> int:
    """The chain. Returns 0 when every step is done (or planned, with `dry_run`)."""
    profiles = opts.profiles or load_profiles()
    hw = opts.hw or hardware.detect()
    os_name = opts.os_name or hw.os
    tier = opts.tier
    if tier is None:
        rec = recommend(hw, profiles)
        if rec.kind != KIND_LOCAL or rec.tier is None:
            opts.say(t("setup.local.not_possible"))
            return 1
        tier = rec.tier
    if str(tier) not in profiles["tiers"]:
        opts.say(t("setup.error.unknown_tier", tier=tier))
        return 2
    if not has_vision(profiles, tier):
        opts.say(t("setup.local.no_vision", tier=tier))
    directory = opts.directory
    artifacts = plan_artifacts(profiles, tier, os_name, nvidia=bool(hw.gpus))
    exe = ".exe" if os_name == "windows" else ""
    done = _load_state(directory)
    swap_cfg = directory / "llama-swap" / "config.yaml"
    roles = profiles["tiers"][str(tier)]["roles"]
    model_ids = list(dict.fromkeys(r["model"] for r in roles.values()))
    resident = roles["mechanical"]["model"]
    swap_ids = [m for m in model_ids if m != resident]
    cli = [sys.executable, "-m", "local_delegate"]
    steps: list[tuple[str, Callable[[], None]]] = []

    def fetch(asset: dict, rel: Path) -> Callable[[], None]:
        def go() -> None:
            dest = download_verified(
                asset["url"], directory / rel, asset["sha256"], opener=opts.opener
            )
            if asset["kind"] == "archive":
                extract_archive(dest, dest.parent / "bin")

        return go

    for name, asset, rel in artifacts:
        steps.append((f"download:{name}", fetch(asset, rel)))

    def make_config() -> None:
        server = _find(directory / "llama.cpp", f"llama-server{exe}")
        if server is None:
            raise SetupError(t("setup.error.no_server"))
        write_swap_config(profiles, tier, directory, server)

    def command(argv: list[str], key: str) -> Callable[[], None]:
        def go() -> None:
            if opts.runner(argv) != 0:
                raise SetupError(t("setup.error.step_failed", step=key))

        return go

    vram = max(hw.best_vram_gb, float(tier))
    init = [
        *cli,
        "init-llamaswap",
        "--config",
        str(swap_cfg),
        "--resident",
        resident,
        "--vram-gb",
        str(vram),
    ]
    if swap_ids:
        init += ["--swap", ",".join(swap_ids)]

    def real_call() -> None:
        if opts.call is None or not opts.call():
            raise SetupError(t("setup.error.call_failed"))

    steps += [
        ("config", make_config),
        ("init-llamaswap", command(init, "init-llamaswap")),
        # T91, H6: the port token before the service, so the daemon starts with it in the store.
        ("token", command([*cli, "install", "--web-token-env"], "install --web-token-env")),
        ("service", command([*cli, "service", "install"], "service install")),
        ("install", command([*cli, "install"], "install")),
        ("doctor", command([*cli, "doctor"], "doctor")),
        ("call", real_call),
    ]
    if opts.only_models:
        steps = steps[: [name for name, _ in steps].index("init-llamaswap") + 1]

    for name, action in steps:
        if name in done:
            opts.say(t("setup.local.skip", step=name))
            continue
        opts.say(t("setup.local.step", step=name))
        if opts.dry_run:
            continue
        try:
            action()
        except SetupError as exc:
            opts.say(t("setup.local.failed", step=name, reason=str(exc)))
            return 1
        done.add(name)
        opts.steps_done.append(name)
        _save_state(directory, done)
    opts.say(t("setup.local.planned") if opts.dry_run else t("setup.local.done"))
    return 0


def backend_call(*, timeout: float = 120.0) -> bool:
    """One real chat call to the configured backend with the mechanical model."""
    from . import config

    body = json.dumps(
        {
            "model": config.MODEL_MECHANICAL,
            "messages": [{"role": "user", "content": "Reply with the word ok."}],
            "max_tokens": 8,
        }
    ).encode()
    req = urllib.request.Request(
        f"{config.BASE_URL}/chat/completions",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    try:
        with _open(req, timeout) as resp:
            return 200 <= resp.status < 300
    except (OSError, urllib.error.URLError):
        return False


# ---------------------------------------------------------------- serve this machine (REQ-036)

TLS_TAILSCALE, TLS_CADDY = "tailscale", "caddy"
# Pinned (T91, H11): the tag whose llama.cpp build is next to the one of the local profiles
# (b12845; the flags of `_swap_models` are those of that build) plus its digest, checked on
# 2026-11-30 against ghcr.io. A moving tag (`:cuda`) changed the server under the same script.
SERVE_IMAGE = (
    "ghcr.io/mostlygeek/llama-swap:v277-cuda-b12843"
    "@sha256:718c4a614579d6ae8ebfa0f56552a745aced1b518e9aed5e993fe2c7ba605a3f"
)
#: Marker in the unit that `serve.sh` replaces with its `$IMAGE`.
_RUNTIME_IMAGE = "__LD_IMAGE__"
SERVE_PORT = 8080
SERVE_FILES = ("serve.sh", "cloud-init.yaml")
_DOMAIN = re.compile(r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")


def _serve_template(name: str) -> str:
    return files("local_delegate").joinpath(f"resources/setup/serve/{name}").read_text("utf-8")


def _fill(text: str, values: dict[str, str]) -> str:
    for key, value in values.items():
        text = text.replace(f"@@{key}@@", value)
    return text


@dataclass
class ServeOptions:
    directory: Path
    tier: int = 24
    tls: str = TLS_TAILSCALE
    domain: str | None = None
    image: str = SERVE_IMAGE
    port: int = SERVE_PORT
    dry_run: bool = False
    profiles: dict | None = None
    say: Callable[[str], None] = print
    written: list[Path] = field(default_factory=list)


def serve_models_yaml(profiles: dict, tier: int) -> str:
    """The models of the tier as llama-swap sees them inside the image (`/models`)."""
    from . import llamaswap_config as lc

    models = _swap_models(
        profiles, tier, "/app/llama-server", lambda mid, name: f"/models/{mid}/{name}"
    )
    return lc.dump_config_str({"includeAliasesInList": True, "models": models}).rstrip("\n")


def _shell_quote(value: str) -> str:
    return "'" + value.replace("'", "'\\''") + "'"


def serve_fetch_lines(profiles: dict, tier: int) -> str:
    lines: list[str] = []
    seen: set[str] = set()
    for role in profiles["tiers"][str(tier)]["roles"].values():
        for key in role.get("files") or [role["model"]]:
            if key in seen:
                continue
            seen.add(key)
            asset = profiles["models"][key]
            _check_url(asset["url"])
            folder = key.removesuffix("-mmproj")
            dest = f"$DATA/models/{folder}/{asset['filename']}"
            lines.append(
                f'fetch {_shell_quote(asset["url"])} "{dest}" {_shell_quote(asset["sha256"])}'
            )
    return "\n".join(lines)


def render_serve(opts: ServeOptions) -> dict[str, str]:
    """The generated files by name. Pure: nothing is written and no network is touched."""
    profiles = opts.profiles or load_profiles()
    if str(opts.tier) not in profiles["tiers"]:
        raise SetupError(t("setup.error.unknown_tier", tier=opts.tier))
    if opts.tls not in (TLS_TAILSCALE, TLS_CADDY):
        raise SetupError(t("setup.serve.error.tls", tls=opts.tls))
    domain = (opts.domain or "").strip().lower()
    if opts.tls == TLS_CADDY and not _DOMAIN.match(domain):
        raise SetupError(t("setup.serve.error.domain"))
    if not 1024 <= opts.port <= 65535:
        raise SetupError(t("setup.serve.error.port", port=opts.port))
    if not re.fullmatch(r"[A-Za-z0-9._/:@-]+", opts.image):
        raise SetupError(t("setup.serve.error.image"))
    values = {"PORT": str(opts.port), "IMAGE": opts.image, "DOMAIN": domain}
    # The unit gets the image when the script runs, so `LOCAL_DELEGATE_IMAGE` there wins.
    unit = _fill(
        _serve_template("local-delegate.service.tmpl"), {**values, "IMAGE": _RUNTIME_IMAGE}
    ).rstrip("\n")
    if opts.tls == TLS_CADDY:
        tls_block = _fill(_serve_template("tls-caddy.sh.tmpl"), values).rstrip("\n")
        tls_name, join_url = "Caddy", f"https://{domain}"
    else:
        tls_block = _serve_template("tls-tailscale.sh.tmpl").rstrip("\n")
        tls_name, join_url = "Tailscale Serve (tailnet only)", "https://<machine>.<tailnet>.ts.net"
    script = _fill(
        _serve_template("serve.sh.tmpl"),
        {
            **values,
            "FETCH_LINES": serve_fetch_lines(profiles, opts.tier),
            "MODELS_YAML": serve_models_yaml(profiles, opts.tier),
            "UNIT": unit,
            "TLS_BLOCK": tls_block,
            "TLS_NAME": tls_name,
            "JOIN_URL": join_url,
        },
    )
    indented = "\n".join(("      " + ln) if ln else "" for ln in script.rstrip("\n").split("\n"))
    cloud = _fill(_serve_template("cloud-init.yaml.tmpl"), {"SCRIPT_INDENTED": indented})
    return {"serve.sh": script, "cloud-init.yaml": cloud}


def run_serve(opts: ServeOptions) -> int:
    """`setup --serve`: write the server script and cloud-init. Applies nothing on this machine."""
    profiles = opts.profiles or load_profiles()
    opts.profiles = profiles
    try:
        pending = [p for p in pending_artifacts(profiles) if p.startswith("models.")]
        if pending and not opts.dry_run:
            raise PendingHash(t("setup.error.pending_hash", name=", ".join(pending)))
        rendered = render_serve(opts)
    except SetupError as exc:
        opts.say(str(exc))
        return 2
    for name in SERVE_FILES:
        opts.say(t("setup.serve.file", name=name, dir=opts.directory))
    if opts.tls == TLS_TAILSCALE:
        opts.say(t("setup.serve.tls_tailscale"))
    else:
        opts.say(t("setup.serve.tls_caddy", domain=opts.domain))
    if opts.dry_run:
        opts.say(t("setup.serve.planned"))
        return 0
    opts.directory.mkdir(parents=True, exist_ok=True)
    for name in SERVE_FILES:
        path = opts.directory / name
        # newline="\n": the script runs on Linux whatever system generated it.
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(rendered[name])
        if sys.platform != "win32":
            path.chmod(0o700)
        opts.written.append(path)
    opts.say(t("setup.serve.done", dir=opts.directory))
    return 0


# ---------------------------------------------------------------- join another machine's backend (REQ-036)

_LOOPBACK = {"localhost", "127.0.0.1", "::1"}


def normalize_join_url(raw: str) -> str:
    """The base URL of the remote backend: https (plain http only to this machine), `/v1` default."""
    parts = urlsplit(raw.strip())
    host = (parts.hostname or "").lower()
    if parts.scheme not in ("http", "https") or not host:
        raise SetupError(t("setup.join.error.url", url=raw))
    if parts.username or parts.password or parts.query or parts.fragment:
        raise SetupError(t("setup.join.error.url", url=raw))
    if parts.scheme == "http" and host not in _LOOPBACK:
        raise SetupError(t("setup.join.error.insecure", url=raw))
    path = parts.path.rstrip("/") or "/v1"
    return f"{parts.scheme}://{parts.netloc}{path}"


@dataclass
class JoinOptions:
    url: str
    key_env: str | None = None
    dry_run: bool = False
    opener: Opener | None = None
    runner: Runner = _default_runner
    ask: Callable[[str], str] | None = None
    store: Any = None
    say: Callable[[str], None] = print


def _read_join_key(opts: JoinOptions) -> str:
    import os

    if opts.key_env:
        value = os.environ.get(opts.key_env, "").strip()
        if not value:
            raise SetupError(t("setup.join.error.key_env", name=opts.key_env))
        return value
    ask = opts.ask
    if ask is None:
        import getpass

        if not sys.stdin.isatty():
            raise SetupError(t("setup.join.error.no_terminal"))
        ask = getpass.getpass
    value = ask(t("setup.join.prompt")).strip()
    if not value:
        raise SetupError(t("setup.join.error.empty"))
    return value


def pair_check(base_url: str, key: str, opener: Opener | None = None) -> None:
    """One authenticated GET over TLS: 2xx pairs, 401/403 is a wrong key, else a failure."""
    from . import providers

    # T91, H8: no proxy and no redirect that carries the key to another host or scheme.
    open_ = opener or providers.key_safe_opener().open
    req = urllib.request.Request(f"{base_url}/models")
    req.add_unredirected_header("Authorization", f"Bearer {key}")
    try:
        with open_(req, timeout=TIMEOUT_S) as resp:
            if not 200 <= resp.status < 300:
                raise SetupError(t("setup.join.error.status", status=resp.status))
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise SetupError(t("setup.join.error.rejected")) from None
        raise SetupError(t("setup.join.error.status", status=exc.code)) from None
    except (OSError, urllib.error.URLError, http.client.HTTPException) as exc:
        raise SetupError(
            t("setup.join.error.unreachable", url=base_url, reason=type(exc).__name__)
        ) from None


def pair(opts: JoinOptions) -> str:
    """Checks the key against the other machine and keeps it in the system store, bound to its host.
    Returns what was done; raises `SetupError`."""
    from . import credential_store, keychain

    store = opts.store or credential_store
    base = normalize_join_url(opts.url)
    key = _read_join_key(opts)
    opts.say(t("setup.join.checking", url=base))
    pair_check(base, key, opts.opener)
    # T91, H1: the key is bound to this backend's host and the old one without a host is
    # retired, so no later `--provider` or `BASE_URL` change can send it somewhere else.
    service = keychain.api_key_service(base) or keychain.API_KEY_SERVICE
    try:
        store.write(service, key)
        keychain.forget(service)
        if store.read(service) != key:
            raise SetupError(t("setup.join.error.store_verify"))
    except credential_store.CredentialStoreError:
        raise SetupError(t("setup.join.error.store_write")) from None
    done = t("setup.join.stored", service=service)
    if keychain.retire_unbound_key(store):
        done += "\n" + t("install.provider.key_unbound_retired")
    return done


def run_join(opts: JoinOptions) -> int:
    """`setup --join <url>`: verify the key over TLS, keep it in the system store, run `install`.

    The key is typed (or read from the environment variable NAMED by `--key-env`), so it is never
    in the command line; it is only ever sent in an `Authorization` header to an https URL.
    """
    from . import keychain

    try:
        base = normalize_join_url(opts.url)
    except SetupError as exc:
        opts.say(str(exc))
        return 2
    # T91, H3: a joined server is a llama-swap even on a public domain (no paid-API mode).
    cli = [
        sys.executable,
        "-m",
        "local_delegate",
        "install",
        "--base-url",
        base,
        "--backend-kind",
        "llama-swap",
    ]
    if opts.dry_run:
        opts.say(t("setup.join.plan_check", url=base))
        opts.say(t("setup.join.plan_store", service=keychain.api_key_service(base)))
        opts.say(t("setup.join.plan_install", url=base))
        opts.say(t("setup.join.planned"))
        return 0
    try:
        opts.say(pair(opts))
        if opts.runner(cli) != 0:
            raise SetupError(t("setup.error.step_failed", step="install"))
    except SetupError as exc:
        opts.say(str(exc))
        return 1
    opts.say(t("setup.join.done", url=base))
    return 0
