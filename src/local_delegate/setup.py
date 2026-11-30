"""setup.py - `setup --detect` and the all-local path with pinned, verified downloads (REQ-035).

`detect` is read-only: it looks at RAM, GPU/VRAM and the operating system, at the backends already
installed and at the ports, and proposes a profile from the table in `resources/setup/profiles.json`
(all local by VRAM tier, or an API, or a rented GPU). Nothing is changed.

`run_local` chains the pinned downloads (llama.cpp, llama-swap, the models), the llama-swap config,
`init-llamaswap`, `service install`, `install`, `doctor` and one real call. It can be resumed:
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
from urllib.parse import urlsplit

from . import hardware
from .i18n import t

#: A "16 GB" card reports 15.9: a tier is reached with this much to spare.
VRAM_SLACK_GB = 0.6
MIN_LOCAL_VRAM_GB = 8
CHUNK = 1 << 20
TIMEOUT_S = 30.0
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

Opener = Callable[[urllib.request.Request], object]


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
    open_url = opener or (lambda req: urllib.request.urlopen(req, timeout=TIMEOUT_S))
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
            for member in tf.getmembers():
                safe(member.name)
                if member.issym() or member.islnk():
                    raise SetupError(t("setup.error.unsafe_member", name=member.name))
            tf.extractall(target, filter="data")


# ---------------------------------------------------------------- the all-local chain

Runner = Callable[[list[str]], int]


def _default_runner(argv: list[str]) -> int:
    return subprocess.run(argv, check=False).returncode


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


def _load_state(directory: Path) -> set[str]:
    try:
        return set(json.loads((directory / STATE_FILE).read_text("utf-8"))["done"])
    except (OSError, ValueError, KeyError, TypeError):
        return set()


def _save_state(directory: Path, done: set[str]) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / STATE_FILE).write_text(json.dumps({"done": sorted(done)}) + "\n", "utf-8")


def plan_artifacts(profiles: dict, tier: int, os_name: str) -> list[tuple[str, dict, Path]]:
    """(name, asset, relative destination) for everything the tier needs, in download order."""
    out: list[tuple[str, dict, Path]] = []
    for section, folder in (("llama_cpp", "llama.cpp"), ("llama_swap", "llama-swap")):
        data = profiles[section]
        asset = data["assets"].get(os_name)
        if asset is None:
            raise SetupError(t("setup.error.no_asset", name=section, os=os_name))
        out.append((section, asset, Path(folder) / data["version"] / asset["filename"]))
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


def write_swap_config(profiles: dict, tier: int, directory: Path, server: Path) -> Path:
    """The llama-swap config of the tier, one model per role (several roles can share one)."""
    from . import llamaswap_config as lc

    models: dict[str, dict] = {}
    for role in profiles["tiers"][str(tier)]["roles"].values():
        mid = role["model"]
        if mid in models:
            continue
        folder = directory / "models" / mid
        cmd = (
            f"{server} --port ${{PORT}} --host 127.0.0.1 "
            f"--model {folder / profiles['models'][mid]['filename']} -ngl 99 -c {role['ctx_size']}"
        )
        if role.get("n_cpu_moe"):
            cmd += f" -ncmoe {role['n_cpu_moe']}"
        for extra in role.get("files") or []:
            if extra.endswith("-mmproj"):
                cmd += f" --mmproj {folder / profiles['models'][extra]['filename']}"
        models[mid] = {"cmd": cmd}
    path = directory / "llama-swap" / "config.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    lc.dump_config({"models": models}, path)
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
    directory = opts.directory
    artifacts = plan_artifacts(profiles, tier, os_name)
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
        ("service", command([*cli, "service", "install"], "service install")),
        ("install", command([*cli, "install"], "install")),
        ("doctor", command([*cli, "doctor"], "doctor")),
        ("call", real_call),
    ]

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
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return 200 <= resp.status < 300
    except (OSError, urllib.error.URLError):
        return False
