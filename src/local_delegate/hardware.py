"""hardware.py - what this machine has, for `setup --detect` (REQ-035).

Read-only and best-effort: every probe can fail and then says "unknown" instead of raising. The
operating system, the RAM and the GPU list are injectable, so tests simulate any machine.

Leaf module: standard library only.
"""

from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass, field

from . import autostart

Runner = Callable[[list[str]], "subprocess.CompletedProcess[str] | None"]

PROBE_TIMEOUT_S = 5.0
_MIB_PER_GB = 1024.0


@dataclass(frozen=True)
class Gpu:
    name: str
    vram_gb: float
    unified: bool = False  # Apple silicon: the "VRAM" is a share of the system RAM


@dataclass(frozen=True)
class Hardware:
    os: str  # "windows", "linux" or "macos"
    ram_gb: float | None
    gpus: tuple[Gpu, ...] = field(default_factory=tuple)

    @property
    def best_vram_gb(self) -> float:
        return max((g.vram_gb for g in self.gpus), default=0.0)


def normalize_os(platform: str | None = None) -> str:
    plat = platform or sys.platform
    if plat.startswith("win"):
        return "windows"
    if plat == "darwin" or plat == "macos":
        return "macos"
    return "linux"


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


def parse_nvidia_smi(output: str) -> tuple[Gpu, ...]:
    """`nvidia-smi --query-gpu=name,memory.total --format=csv,noheader,nounits` -> GPUs."""
    gpus: list[Gpu] = []
    for line in output.splitlines():
        name, sep, mem = line.rpartition(",")
        if not sep:
            continue
        try:
            mib = float(mem.strip().split()[0])
        except (ValueError, IndexError):
            continue
        gpus.append(Gpu(name=name.strip(), vram_gb=round(mib / _MIB_PER_GB, 1)))
    return tuple(gpus)


def _nvidia_gpus(runner: Runner) -> tuple[Gpu, ...]:
    if runner is _default_runner and shutil.which("nvidia-smi") is None:
        return ()
    done = runner(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"])
    if done is None or done.returncode != 0:
        return ()
    return parse_nvidia_smi(done.stdout or "")


def _ram_gb(os_name: str, runner: Runner) -> float | None:
    try:
        if os_name == "windows":

            class _Mem(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            mem = _Mem()
            mem.dwLength = ctypes.sizeof(_Mem)
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)):  # type: ignore[attr-defined]
                return None
            return round(mem.ullTotalPhys / 1024**3, 1)
        if os_name == "macos":
            done = runner(["sysctl", "-n", "hw.memsize"])
            if done is None or done.returncode != 0:
                return None
            return round(int(done.stdout.strip()) / 1024**3, 1)
        with open("/proc/meminfo", encoding="utf-8") as f:
            for line in f:
                if line.startswith("MemTotal:"):
                    return round(int(line.split()[1]) / 1024**2, 1)
    except (OSError, ValueError, AttributeError):
        return None
    return None


def detect(
    *,
    platform: str | None = None,
    runner: Runner | None = None,
    ram_gb: float | None = None,
    gpus: tuple[Gpu, ...] | None = None,
) -> Hardware:
    """Probe this machine; `ram_gb` and `gpus` replace the probes (tests, simulations)."""
    run = runner or _default_runner
    os_name = normalize_os(platform)
    ram = ram_gb if ram_gb is not None else _ram_gb(os_name, run)
    found = gpus if gpus is not None else _nvidia_gpus(run)
    if not found and os_name == "macos" and platform is None and os.uname().machine == "arm64":
        # Apple silicon: the GPU shares the RAM; about two thirds are usable for a model.
        found = (Gpu("Apple GPU", round((ram or 0) * 0.66, 1), unified=True),)
    return Hardware(os=os_name, ram_gb=ram, gpus=tuple(found))
