"""gpu_contention.py - who else holds the backend's GPU when a send runs out of time (issue #750).

A `read_timeout` on a local llama-swap can come from another process that computes on the same
GPU (a lab llama-swap on another port, a stray llama-server). The program can see it, so the
error says it instead of leaving the caller to guess. Everything is best-effort: a remote or
non-llama-swap backend, a missing `nvidia-smi`, a probe that fails or runs out of its short cap
all give `None` (no text, never a false alert), and nothing here raises.

The backend's own processes are the tree under the process that listens on the backend's port;
the other compute processes of the GPU are the foreign ones. Runners are injectable for tests.

Leaf module apart from `autostart` (absolute path of system programs) and `config`.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urlsplit

from . import autostart, config

Runner = Callable[[list[str]], "subprocess.CompletedProcess[str] | None"]

#: Cap of EACH probe; the whole check is a handful of them, run once on an already failed call.
PROBE_TIMEOUT_S = 3.0
#: A compute process with a KNOWN memory counts only from this size: under WDDM (Windows) the
#: list also holds desktop processes (explorer, Edge...) with tiny or unknown memory.
MIN_FOREIGN_MIB = 512
#: Executable names (lower case, without `.exe`) that are inference servers. With an unknown
#: memory (`[N/A]`, what WDDM reports) only these count; any other such process is ignored.
INFERENCE_SERVERS = (
    "llama-server",
    "llama-swap",
    "llama-cli",
    "ollama",
    "vllm",
    "koboldcpp",
    "lmstudio",
    "llamafile",
    "text-generation-launcher",
)
#: The GPU counts as full from this share of its memory in use.
FULL_RATIO = 0.9


@dataclass(frozen=True)
class Foreign:
    pid: int
    name: str
    mib: int | None


def _is_inference_server(name: str) -> bool:
    low = name.lower().removesuffix(".exe")
    return any(low.startswith(known) for known in INFERENCE_SERVERS)


def _counts(app: Foreign) -> bool:
    """A real competitor: a big known memory, or an inference server when the memory is unknown."""
    if app.mib is None:
        return _is_inference_server(app.name)
    return app.mib >= MIN_FOREIGN_MIB


@dataclass(frozen=True)
class Contention:
    full: bool
    used_pct: int | None
    foreign: tuple[Foreign, ...]


def _default_runner(argv: list[str]) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(
            autostart.resolve_argv(argv),
            capture_output=True,
            text=True,
            timeout=PROBE_TIMEOUT_S,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        return None


def _out(runner: Runner, argv: list[str]) -> str | None:
    done = runner(argv)
    if done is None or done.returncode != 0:
        return None
    return done.stdout or ""


def parse_compute_apps(output: str) -> list[Foreign]:
    """`--query-compute-apps=pid,process_name,used_memory --format=csv,noheader` -> processes."""
    apps: list[Foreign] = []
    for line in output.splitlines():
        head, _, mem = line.rpartition(",")
        pid_text, _, name = head.partition(",")
        if not pid_text.strip().isdigit():
            continue
        match = re.match(r"\s*(\d+)", mem)
        name = name.strip()
        base = re.split(r"[/\\]", name)[-1] or name
        apps.append(Foreign(int(pid_text), base, int(match.group(1)) if match else None))
    return apps


def _used_pct(output: str) -> int | None:
    """Highest `used/total` of `--query-gpu=memory.used,memory.total --format=csv,noheader,nounits`."""
    best: int | None = None
    for line in output.splitlines():
        try:
            used, total = (float(x) for x in line.split(","))
        except ValueError:
            continue
        if total > 0:
            pct = round(100 * used / total)
            best = pct if best is None else max(best, pct)
    return best


def _port(url: str) -> int | None:
    with_port = urlsplit(url)
    try:
        return with_port.port
    except ValueError:
        return None


def _listener_pid(runner: Runner, port: int) -> int | None:
    if sys.platform.startswith("win"):
        text = _out(runner, ["netstat", "-ano", "-p", "TCP"])
        if text is None:
            return None
        for line in text.splitlines():
            cols = line.split()
            if (
                len(cols) >= 5
                and cols[3].upper() == "LISTENING"
                and cols[1].rsplit(":", 1)[-1] == str(port)
                and cols[4].isdigit()
            ):
                return int(cols[4])
        return None
    text = _out(runner, ["ss", "-ltnpH"])
    if text is None:
        return None
    for line in text.splitlines():
        if re.search(rf":{port}\s", line):
            hit = re.search(r"pid=(\d+)", line)
            if hit:
                return int(hit.group(1))
    return None


def _parents(runner: Runner) -> dict[int, int] | None:
    """`{pid: parent pid}` of every process."""
    if sys.platform.startswith("win"):
        script = (
            "Get-CimInstance Win32_Process | ForEach-Object "
            "{ '{0},{1}' -f $_.ProcessId,$_.ParentProcessId }"
        )
        text = _out(runner, ["powershell", "-NoProfile", "-NonInteractive", "-Command", script])
    else:
        text = _out(runner, ["ps", "-eo", "pid=,ppid="])
    if text is None:
        return None
    table: dict[int, int] = {}
    for line in text.splitlines():
        nums = re.findall(r"\d+", line)
        if len(nums) >= 2:
            table[int(nums[0])] = int(nums[1])
    return table or None


def _tree(root: int, parents: dict[int, int]) -> set[int]:
    owned = {root}
    grew = True
    while grew:
        grew = False
        for pid, parent in parents.items():
            if parent in owned and pid not in owned:
                owned.add(pid)
                grew = True
    return owned


def probe(runner: Runner | None = None, url: str | None = None) -> Contention | None:
    """The foreign compute processes on the backend's GPU, or `None` when there are none or the
    answer is not certain (remote backend, no `nvidia-smi`, backend process not found...)."""
    try:
        base = url if url is not None else config.BASE_URL
        if config.backend_origin(base) != "local" or not config.backend_is_llamaswap(base):
            return None
        port = _port(base)
        run = runner or _default_runner
        if port is None:
            return None
        if runner is None and autostart.system_exe("nvidia-smi") is None:
            return None
        apps_text = _out(
            run,
            [
                "nvidia-smi",
                "--query-compute-apps=pid,process_name,used_memory",
                "--format=csv,noheader",
            ],
        )
        if not apps_text:
            return None
        apps = parse_compute_apps(apps_text)
        if not apps:
            return None
        root = _listener_pid(run, port)
        parents = _parents(run)
        if root is None or parents is None:
            return None
        owned = _tree(root, parents)
        owned.add(os.getpid())
        foreign = tuple(a for a in apps if a.pid not in owned and _counts(a))
        if not foreign:
            return None
        mem_text = _out(
            run,
            [
                "nvidia-smi",
                "--query-gpu=memory.used,memory.total",
                "--format=csv,noheader,nounits",
            ],
        )
        pct = _used_pct(mem_text) if mem_text else None
        return Contention(pct is not None and pct >= FULL_RATIO * 100, pct, foreign)
    except Exception:
        return None
