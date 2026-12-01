"""Benchmark reproducible para backends locales densos y Mixture of Experts.

El runner no arranca, descarga ni reconfigura modelos. Ejecuta el corpus v2 de tareas reales
(fuentes congeladas y verificadas por hash) contra un endpoint OpenAI-compatible ya aislado por
el operador, y escribe JSONL sin prompts ni secretos.
"""

from __future__ import annotations

import argparse
import base64
import csv
import ctypes
import functools
import hashlib
import json
import logging
import os
import re
import secrets
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Self

import httpx2

from . import autostart, backend_params, config, failures, legacy_names, token_source
from .i18n import t

# El muestreo frecuente de /metrics no debe convertir el benchmark en un log de cada GET.
logging.getLogger("httpx2").setLevel(logging.WARNING)

_METRIC_RE = re.compile(r"^(?P<name>[a-zA-Z_:][a-zA-Z0-9_:]*)(?:\{[^}]*\})?\s+(?P<value>\S+)$")
_TRACKED_METRICS = {
    "llamaswap_memory_used_bytes",
    "llamaswap_gpu_memory_used_bytes",
    "llamaswap_gpu_util_percent",
    "llamaswap_gpu_power_draw_watts",
}


# --- Corpus v2: tareas reales con fuentes congeladas (protocolo-f2.md §4.6) ----------------------

_CORPUS_KINDS = {"quality", "ceiling"}
_CORPUS_ROLES = {"mechanical", "long", "code", "vision"}
_CORPUS_PROVENANCES = {"frozen", "generated", "reconstructed", "made_up"}
_CORPUS_MEDIA = {"text", "image"}


@dataclass(frozen=True)
class CorpusCase:
    id: str
    tool: str
    role: str
    kind: str
    provenance: str
    media_type: str
    source_file: str
    source: bytes
    raw: dict[str, Any]


@dataclass(frozen=True)
class Corpus:
    cases: list[CorpusCase]
    controls: list[dict[str, Any]]
    production_config: dict[str, Any]


def _frozen_source(corpus_dir: Path, entry: dict[str, Any]) -> bytes:
    name = str(entry.get("source_file", ""))
    # Nunca una ruta viva: dos casos apuntaban a ficheros que el propio plan edita, y un hash
    # contra una ruta que cambia se invalida solo.
    if not name or Path(name).name != name:
        raise ValueError(t("cli.benchmark.source_file_not_a_name", case=entry.get("id")))
    path = corpus_dir / "fuentes" / name
    if not path.is_file():
        raise ValueError(t("cli.benchmark.source_missing", case=entry.get("id"), name=name))
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != entry.get("source_sha256"):
        # Correr otro contenido con el mismo id daria numeros de un caso que no es el del JSONL.
        raise ValueError(t("cli.benchmark.source_sha256_mismatch", case=entry.get("id"), name=name))
    return data


def load_corpus(path: Path) -> Corpus:
    """Carga el corpus v2 y verifica el hash de cada fuente y de cada control antes de nada."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema_version") != 2 or not isinstance(data.get("cases"), list):
        raise ValueError(t("cli.benchmark.invalid_corpus"))
    cases: list[CorpusCase] = []
    seen: set[str] = set()
    for raw in data["cases"]:
        raw = legacy_names.normalize("benchmark_corpus", raw)
        case_id = str(raw.get("id", "")).strip()
        if not case_id or case_id in seen:
            raise ValueError(t("cli.benchmark.bad_case_id", case=repr(case_id)))
        seen.add(case_id)
        for field_name, allowed in (
            ("kind", _CORPUS_KINDS),
            ("role", _CORPUS_ROLES),
            ("provenance", _CORPUS_PROVENANCES),
            ("media_type", _CORPUS_MEDIA),
        ):
            if raw.get(field_name) not in allowed:
                raise ValueError(
                    t(
                        "cli.benchmark.invalid_field",
                        case=case_id,
                        field=field_name,
                        value=repr(raw.get(field_name)),
                    )
                )
        cases.append(
            CorpusCase(
                id=case_id,
                tool=str(raw["tool"]),
                role=raw["role"],
                kind=raw["kind"],
                provenance=raw["provenance"],
                media_type=raw["media_type"],
                source_file=raw["source_file"],
                source=_frozen_source(path.parent, raw),
                raw=raw,
            )
        )
    controls = list(data.get("controls") or [])
    for control in controls:
        _frozen_source(path.parent, control)
    return Corpus(cases, controls, dict(data.get("production_config") or {}))


def parse_prometheus_metrics(text: str) -> dict[str, float]:
    """Extrae solo gauges operativos agregando series repetidas por suma."""
    values: dict[str, float] = {}
    for line in text.splitlines():
        match = _METRIC_RE.match(line.strip())
        if not match or match.group("name") not in _TRACKED_METRICS:
            continue
        try:
            value = float(match.group("value"))
        except ValueError:
            continue
        name = match.group("name")
        values[name] = values.get(name, 0.0) + value
    return values


# --- Puntuacion (protocolo-f2.md §4.7) -----------------------------------------------------------


def normalize_for_match(text: str) -> str:
    """NFKD, sin marcas combinantes y casefold.

    NFKD solo no basta: descompone la «ó» en «o» mas un acento suelto, y el acento sigue ahi. Es
    el defecto de julio: un resumen en espanol correcto perdia cobertura por escribir bien.
    """
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()


def _json_object(text: str) -> dict[str, Any] | None:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.IGNORECASE)
    try:
        payload = json.loads(cleaned)
    except (json.JSONDecodeError, TypeError):
        return None
    return payload if isinstance(payload, dict) else None


# --- Ejecucion del codigo generado (protocolo-f2.md §4.7 punto 6) ---------------------------------

EXEC_TIMEOUT_S = 10.0
# Una comprobacion es {"expr", "expected"} o {"expr", "raises"}. `expected` exige tambien el TIPO:
# la especificacion pide un int, y 45.0 no lo es. El proceso que corre el codigo generado NO juzga:
# no recibe los valores esperados (el padre se los guarda), borra `checks.json` antes de ejecutar,
# y solo devuelve, por cada expresion, el nombre del tipo y el valor que salio (o el nombre de la
# excepcion). Lo hace por una linea que lleva un testigo aleatorio que el padre pasa por el entorno
# y el hijo retira antes de ejecutar: un `print`, un `sys.exit` o un `os._exit` del codigo generado
# no pueden fingir un resultado. El padre compara. No es un sandbox: codigo hostil que husmee en los
# marcos de pila del hijo podria leer el testigo (decision del usuario, tarea 19).
_HARNESS = r"""
import json, os
_token = os.environ.pop("LD_HARNESS_TOKEN")
_dumps, _write = json.dumps, os.write
_exprs = json.load(open("checks.json", encoding="utf-8"))
os.remove("checks.json")
_ns = {"__name__": "generado"}
try:
    exec(compile(open("generated.py", encoding="utf-8").read(), "generated.py", "exec"), _ns)
    _loaded = True
except BaseException:
    _loaded = False
_out = []
for _e in _exprs:
    if not _loaded:
        _out.append({"loaded": False})
        continue
    try:
        _v = eval(_e, _ns)
        try:
            _dumps(_v)
            _out.append({"type": type(_v).__name__, "value": _v})
        except BaseException:
            _out.append({"type": type(_v).__name__, "not_json": True})
    except BaseException as _exc:
        _out.append({"raises": type(_exc).__name__})
_write(1, ("\n" + _token + _dumps(_out) + "\n").encode("utf-8"))
"""


def _judge_check(check: Mapping[str, Any], got: Any) -> bool:
    """Una comprobacion contra lo que devolvio el proceso aparte; todo lo raro cuenta como fallo."""
    if not isinstance(got, dict):
        return False
    if "raises" in check:
        return got.get("raises") == check["raises"]
    if "raises" in got or got.get("not_json") or "type" not in got or "value" not in got:
        return False
    expected = check.get("expected")
    return got["type"] == type(expected).__name__ and got["value"] == expected


def run_execution_checks(code: str, checks: Sequence[dict[str, Any]]) -> list[bool]:
    """Ejecuta el codigo que produccion escribiria a disco y devuelve que comprobaciones pasan.

    Es codigo escrito por un modelo, asi que corre aparte y acotado: otro proceso con `-I` (sin
    variables PYTHON* ni site de usuario), una carpeta temporal como directorio, entorno vacio (ni
    una credencial del operador), sin stdin y con tiempo maximo. Ese proceso solo evalua; quien
    compara es este. No es un sandbox del sistema: el operador lo acepta al correr el caso
    (decision del usuario, tarea 19).
    """
    from .server import _strip_fences  # lo mismo que `local_boilerplate` deja en el fichero

    failed = [False] * len(checks)
    token = secrets.token_hex(16)
    env = {"LD_HARNESS_TOKEN": token}
    if "SYSTEMROOT" in os.environ:
        env["SYSTEMROOT"] = os.environ["SYSTEMROOT"]
    with tempfile.TemporaryDirectory(prefix="ld-exec-") as workdir:
        Path(workdir, "generated.py").write_text(_strip_fences(code), encoding="utf-8")
        # Solo las expresiones: lo esperado no sale de este proceso.
        Path(workdir, "checks.json").write_text(
            json.dumps([c["expr"] for c in checks]), encoding="utf-8"
        )
        try:
            proc = subprocess.run(
                [sys.executable, "-I", "-c", _HARNESS],
                cwd=workdir,
                env=env,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=EXEC_TIMEOUT_S,
            )
        except subprocess.TimeoutExpired:
            return failed
    reply = [ln[len(token) :] for ln in proc.stdout.splitlines() if ln.startswith(token)]
    try:
        results = json.loads(reply[-1]) if reply else None
    except json.JSONDecodeError:
        return failed
    if not isinstance(results, list) or len(results) != len(checks):
        return failed
    return [_judge_check(c, r) for c, r in zip(checks, results, strict=True)]


# --- Conteos contra la fuente (protocolo-f2.md §4.7 punto 7) --------------------------------------

_RULE_CODE = re.compile(r"(?<![A-Za-z0-9])[A-Z]+[0-9]+(?![A-Za-z0-9])")
# Un entero suelto: ni pegado a letras o `_` (`v0`), ni parte de un decimal (`3.12`). Un punto de
# final de frase («D102: 7.») no lo anula.
_LOOSE_INT = re.compile(r"(?<![\w.])\d+(?!\w|\.\d)")


def check_counts(text: str, counts: Mapping[str, Sequence[int]]) -> list[str]:
    """Las reglas cuyo conteo NO cuadra con la fuente.

    Cada entero pertenece a la regla que tiene DELANTE en su linea, hasta la siguiente regla: asi
    «T201 (2), COM812 (1)» da 2 a T201 y 1 a COM812. Cuadra si la regla tiene al menos uno y todos
    estan entre los validos: el total, cuantos archivos la tienen o lo que suma en alguno. Una regla
    nombrada sin conteo no cuadra: la tarea lo pide. CP-3 vio al 2B escribir «T201: 10 archivos (3
    por archivo)» con 5 archivos y 101 avisos, y la cobertura de terminos le daba 1,0.
    """
    numbers: dict[str, list[int]] = {rule: [] for rule in counts}
    for line in text.splitlines():
        codes = list(_RULE_CODE.finditer(line))
        for index, code in enumerate(codes):
            if code.group() not in numbers:
                continue
            end = codes[index + 1].start() if index + 1 < len(codes) else len(line)
            numbers[code.group()] += [int(n) for n in _LOOSE_INT.findall(line[code.end() : end])]
    return [
        rule
        for rule, allowed in counts.items()
        if not numbers[rule] or not set(numbers[rule]) <= set(allowed)
    ]


def score_output(
    case: dict[str, Any], text: str, finish_reason: str | None, *, repeated: bool = False
) -> dict[str, Any]:
    """Puntua una respuesta de calidad y dice QUE componente la hundio (`zero_by`).

    Sin `zero_by`, CP-4 no podria saber si el puntuador acerto por la senal correcta: si la mala
    cae por `json_valid` cuando el defecto plantado era un hecho falso, acierta por la razon
    equivocada y no vale.
    """
    expected = list(case.get("expected_terms") or [])
    forbidden = list(case.get("forbidden_terms") or [])
    fields = list(case.get("expected_json_fields") or [])
    plain = normalize_for_match(text)
    matched = [term for term in expected if normalize_for_match(term) in plain]
    hits = [term for term in forbidden if normalize_for_match(term) in plain]
    components: dict[str, Any] = {
        "coverage": round(len(matched) / len(expected), 4) if expected else None,
        "matched_terms": matched,
        "forbidden_hits": hits,
        "json_valid": None,
        "json_fields_ratio": None,
        "execution_ratio": None,
        "execution_passed": None,
        "counts_ratio": None,
        "counts_wrong": None,
        "format_ok": None,
        "format_words": None,
        "format_list_lines": None,
    }
    fmt = dict(case.get("expected_format") or {})
    if fmt:
        # P-15: comprobar la instruccion de la tool (limite de palabras, prosa). Se GUARDA pero no
        # entra en la calidad: con 6 pares coincidio con el juicio humano en 5, poco para decidir.
        words = len(re.findall(r"\w+", text))
        list_lines = sum(
            1 for line in text.splitlines() if re.match(r"\s*(?:[-*+]|\d+[.)])\s", line)
        )
        components["format_words"] = words
        components["format_list_lines"] = list_lines
        components["format_ok"] = (words <= fmt["max_words"] if "max_words" in fmt else True) and (
            list_lines == 0 if fmt.get("prose") else True
        )
    counts = dict(case.get("expected_counts") or {})
    if counts:
        wrong = check_counts(text, counts)
        components["counts_wrong"] = wrong
        components["counts_ratio"] = round((len(counts) - len(wrong)) / len(counts), 4)
    if fields:
        obj = _json_object(text)
        components["json_valid"] = obj is not None
        if obj is not None:
            present = sum(1 for name in fields if name in obj)
            components["json_fields_ratio"] = round(present / len(fields), 4)
    if finish_reason == "length":
        if repeated:
            # Ya se repitio con el doble de max_tokens y sigue sin terminar: no es un limite
            # nuestro, es el modelo. CP-3 (tarea 19) vio un bucle de «D102 (Docstrings)» salir
            # «sin puntuacion» y caer del agregado, que premia justo al que peor lo hizo.
            return {
                **components,
                "quality": 0.0,
                "zero_by": "truncated_repeated",
                "truncated": True,
            }
        # La primera vez no es mala calidad: la respuesta no termino. El runner la repite con mas
        # max_tokens (§4.7 punto 3), y puntuarla aqui hundiria a un modelo por un limite nuestro.
        return {**components, "quality": None, "zero_by": None, "truncated": True}
    checks = list(case.get("execution_checks") or [])
    if checks:
        passed = run_execution_checks(text, checks)
        components["execution_passed"] = passed
        components["execution_ratio"] = round(sum(passed) / len(passed), 4)
    quality: float | None
    zero_by: str | None = None
    if hits:
        # El unico detector barato de alucinacion: acertar lo demas no lo compensa.
        quality, zero_by = 0.0, "forbidden_terms"
    elif fields and not components["json_valid"]:
        quality, zero_by = 0.0, "json_valid"
    else:
        parts = {
            "coverage": components["coverage"],
            "json_fields": components["json_fields_ratio"],
            "execution": components["execution_ratio"],
            "counts": components["counts_ratio"],
        }
        present_parts = {name: value for name, value in parts.items() if value is not None}
        quality = min(present_parts.values()) if present_parts else None
        if quality == 0:
            zero_by = next(name for name, value in present_parts.items() if value == 0)
    return {**components, "quality": quality, "zero_by": zero_by, "truncated": False}


class MetricsSampler:
    """Muestrea /metrics durante la request para no confundir before/after con el pico."""

    def __init__(
        self, url: str, interval: float = 0.25, headers: dict[str, str] | None = None
    ) -> None:
        self.url = url
        self.interval = interval
        self.headers = headers or {}
        self.samples: list[dict[str, float]] = []
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def __enter__(self) -> Self:
        def sample() -> None:
            while not self._stop.is_set():
                try:
                    response = httpx2.get(
                        self.url, timeout=1.0, headers=self.headers, trust_env=False
                    )
                    if response.is_success:
                        self.samples.append(parse_prometheus_metrics(response.text))
                except httpx2.HTTPError:
                    # Muestreo best-effort: si una lectura falla —el backend está ocupado
                    # cargando un modelo, o cierra la conexión— se descarta ESA muestra y se
                    # sigue muestreando. Propagar mataría el hilo, y con él el benchmark entero
                    # que es lo que se está midiendo.
                    pass
                self._stop.wait(self.interval)

        self._thread = threading.Thread(target=sample, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *_args: object) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2.0)

    def peaks(self) -> dict[str, float]:
        names = {name for sample in self.samples for name in sample}
        return {name: max(sample.get(name, 0.0) for sample in self.samples) for name in names}


# --- Sonda de recursos por proceso (Windows) ---------------------------------------------------
#
# REQ-F2-3 pide memoria del PROCESO y no del sistema: medir la RAM del sistema fue el error 1 del
# canary de julio, y `llamaswap_memory_used_bytes` es candidato a repetirlo. Cada supuesto de este
# bloque se verifico por ejecucion antes de escribirlo (SDD delegacion-precisa-y-fiable,
# protocolo-f2.md §3.4, tarea 12). Sin dependencias nuevas: ctypes y typeperf son stdlib y sistema.

_MIB = 1024 * 1024
_TH32CS_SNAPPROCESS = 0x00000002
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_INVALID_HANDLE = ctypes.c_void_p(-1).value

# La instancia es pid_<pid>_luid_<luid>_phys_<n>, y un PID tiene UNA POR ADAPTADOR (hasta tres en
# la maquina de medida). Sin filtrar por LUID se sumaria la VRAM de la iGPU a la de la NVIDIA.
_GPU_PROCESS_COLUMN_RE = re.compile(
    r"GPU Process Memory\(pid_(?P<pid>\d+)_luid_(?P<luid>0x[0-9a-f]+_0x[0-9a-f]+)_phys_\d+\)"
    r"\\(?P<counter>Dedicated Usage|Shared Usage)$",
    re.IGNORECASE,
)
_GPU_ADAPTER_COLUMN_RE = re.compile(
    r"GPU Adapter Memory\(luid_(?P<luid>0x[0-9a-f]+_0x[0-9a-f]+)_phys_\d+\)\\Dedicated Usage$",
    re.IGNORECASE,
)
_COUNTER_KEYS = {"dedicated usage": "dedicated", "shared usage": "shared"}


def probe_supported() -> bool:
    """La sonda solo existe en Windows: Toolhelp32, psapi y typeperf no tienen equivalente aqui."""
    return sys.platform == "win32"


@dataclass(frozen=True)
class ResourceSample:
    """Una lectura de la sonda. `None` significa «sin muestra», nunca cero."""

    pid: int | None
    private_bytes: int | None = None
    working_set_bytes: int | None = None
    vram_dedicated_bytes: int | None = None
    vram_shared_bytes: int | None = None
    reason: str | None = None


@dataclass(frozen=True)
class VramReading:
    dedicated_bytes: int | None
    shared_bytes: int | None
    process_gone: bool = False


def _csv_row(line: str) -> list[str] | None:
    # typeperf mezcla el CSV con mensajes en la pagina de codigos de la consola («Se est�
    # saliendo»): solo son datos las lineas que empiezan por comillas.
    stripped = line.strip()
    if not stripped.startswith('"'):
        return None
    return next(csv.reader([stripped]))


def parse_typeperf_header(line: str, pid: int, luid: str) -> dict[int, str] | None:
    """Columnas de la instancia pedida, `{indice: "dedicated" | "shared"}`.

    Devuelve `None` si la linea no es la cabecera, y `{}` si lo es pero no trae esa instancia: un
    LUID equivocado tiene que acabar en cero muestras visibles, no en la VRAM de otro adaptador.
    """
    row = _csv_row(line)
    if not row or "PDH-CSV" not in row[0]:
        return None
    columns: dict[int, str] = {}
    for index, name in enumerate(row[1:], start=1):
        match = _GPU_PROCESS_COLUMN_RE.search(name)
        if match and int(match["pid"]) == pid and match["luid"].casefold() == luid.casefold():
            columns[index] = _COUNTER_KEYS[match["counter"].casefold()]
    return columns


def parse_typeperf_sample(line: str, columns: dict[int, str]) -> VramReading | None:
    """Una fila de muestras. `None` si la linea no es una fila de datos."""
    row = _csv_row(line)
    if not row or "PDH-CSV" in row[0] or not columns:
        return None
    totals: dict[str, int] = {}
    for index, key in columns.items():
        raw = row[index].strip() if index < len(row) else ""
        try:
            value = float(raw)
        except ValueError:
            continue
        if value < 0:
            # Cuando el PID muere, typeperf NO se cierra ni deja el campo vacio: emite -1 cada
            # segundo hasta agotar -sc (medido en la tarea 12). Es la senal de reresolver.
            return VramReading(None, None, process_gone=True)
        totals[key] = totals.get(key, 0) + int(value)
    if not totals:
        return None
    return VramReading(totals.get("dedicated"), totals.get("shared"))


def parse_adapter_dedicated(output: str) -> dict[str, int]:
    """`typeperf "\\GPU Adapter Memory(*)\\Dedicated Usage" -sc 1` -> `{luid: bytes}`."""
    header: list[str] | None = None
    for line in output.splitlines():
        row = _csv_row(line)
        if not row:
            continue
        if header is None:
            if "PDH-CSV" in row[0]:
                header = row
            continue
        values: dict[str, int] = {}
        for name, raw in zip(header[1:], row[1:], strict=False):
            match = _GPU_ADAPTER_COLUMN_RE.search(name)
            try:
                value = float(raw)
            except ValueError:
                continue
            if match and value >= 0:
                values[match["luid"]] = values.get(match["luid"], 0) + int(value)
        return values
    return {}


def choose_gpu_luid(
    adapter_dedicated: dict[str, int], nvidia_used_mib: float, tolerance_mib: float = 128.0
) -> str | None:
    """El LUID cuyo `Dedicated Usage` cuadra con la memoria usada que reporta `nvidia-smi`.

    Ni `nvidia-smi` expone el LUID ni los contadores de Windows dicen que adaptador es cual; la
    tarea 12 los empareja asi a mano (951,7 MiB contra 942). Si no hay exactamente un candidato
    dentro de la tolerancia no se adivina: se pide `--gpu-luid`.
    """
    matches = [
        luid
        for luid, used in adapter_dedicated.items()
        if abs(used / _MIB - nvidia_used_mib) <= tolerance_mib
    ]
    return matches[0] if len(matches) == 1 else None


def resolve_gpu_luid(run: Callable[..., Any] = subprocess.run) -> str | None:
    """Resuelve el LUID de la NVIDIA con `typeperf` y `nvidia-smi`; `None` si no es inequivoco."""
    try:
        adapters = run(
            autostart.resolve_argv(
                ["typeperf", r"\GPU Adapter Memory(*)\Dedicated Usage", "-sc", "1"]
            ),
            capture_output=True,
            text=True,
            encoding="mbcs" if sys.platform == "win32" else "utf-8",
            errors="replace",
            timeout=30,
        )
        smi = run(
            autostart.resolve_argv(
                ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"]
            ),
            capture_output=True,
            text=True,
            timeout=30,
        )
        lines = [line for line in smi.stdout.splitlines() if line.strip()]
        if len(lines) != 1:
            return None
        return choose_gpu_luid(parse_adapter_dedicated(adapters.stdout), float(lines[0]))
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


@functools.cache
def _win32_api() -> SimpleNamespace:
    # Solo `import`: CodeQL marca mezclar `import ctypes` con `from ctypes import`, y ruff (PLR0402)
    # marca el alias. El submodulo se importa aqui porque solo existe para Windows.
    import ctypes.wintypes

    wintypes = ctypes.wintypes

    class ProcessEntry32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", wintypes.LONG),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * 260),
        ]

    class ProcessMemoryCountersEx(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t),
            ("PeakPagefileUsage", ctypes.c_size_t),
            ("PrivateUsage", ctypes.c_size_t),
        ]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
    psapi = ctypes.WinDLL("psapi", use_last_error=True)  # type: ignore[attr-defined]
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    for function in (kernel32.Process32FirstW, kernel32.Process32NextW):
        function.argtypes = [wintypes.HANDLE, ctypes.POINTER(ProcessEntry32W)]
        function.restype = wintypes.BOOL
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    psapi.GetProcessMemoryInfo.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(ProcessMemoryCountersEx),
        wintypes.DWORD,
    ]
    psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
    return SimpleNamespace(
        kernel32=kernel32,
        psapi=psapi,
        ProcessEntry32W=ProcessEntry32W,
        ProcessMemoryCountersEx=ProcessMemoryCountersEx,
    )


def list_processes() -> dict[int, str]:
    """PID -> nombre de imagen, por Toolhelp32. Vacio fuera de Windows."""
    if sys.platform != "win32":
        return {}
    api = _win32_api()
    snapshot = api.kernel32.CreateToolhelp32Snapshot(_TH32CS_SNAPPROCESS, 0)
    if not snapshot or snapshot == _INVALID_HANDLE:
        return {}
    try:
        entry = api.ProcessEntry32W()
        entry.dwSize = ctypes.sizeof(entry)
        result: dict[int, str] = {}
        ok = api.kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
        while ok:
            result[int(entry.th32ProcessID)] = str(entry.szExeFile)
            ok = api.kernel32.Process32NextW(snapshot, ctypes.byref(entry))
        return result
    finally:
        api.kernel32.CloseHandle(snapshot)


def find_pids(name: str, lister: Callable[[], dict[int, str]] = list_processes) -> list[int]:
    # Windows lists image names with their extension: `llama-server` alone never matched and the
    # whole batch was annulled with zero samples and no warning (#747).
    wanted = {name.casefold()}
    if not Path(name).suffix:
        wanted.add(f"{name}.exe".casefold())
    return sorted(pid for pid, image in lister().items() if image.casefold() in wanted)


def read_process_memory(pid: int) -> tuple[int, int] | None:
    """`(PrivateUsage, WorkingSetSize)` del proceso, o `None` si no se puede abrir.

    Los dos salen de la misma llamada y se guardan siempre (P-11): con los pesos mapeados desde el
    GGUF, lo mapeado no es memoria privada y `PrivateUsage` no ve los expertos de un MoE. Que modo
    de carga lo evita se decide en CP-2b, sin tocar este codigo. Sin elevar, abrir un proceso de
    otro usuario da acceso denegado (`dwm`, `System`): eso es «sin muestra», no una excepcion.
    """
    if sys.platform != "win32":
        return None
    api = _win32_api()
    handle = api.kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return None
    try:
        counters = api.ProcessMemoryCountersEx()
        counters.cb = ctypes.sizeof(counters)
        if not api.psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
            return None
        return int(counters.PrivateUsage), int(counters.WorkingSetSize)
    finally:
        api.kernel32.CloseHandle(handle)


class TypeperfStream:
    """Flujo continuo de VRAM de UN PID, a 1 Hz.

    Vive mientras el PID no cambie: arrancar `typeperf` cuesta 1,4-2,8 s hasta la cabecera, asi
    que la lectura «sincrona» de VRAM es la ultima muestra del flujo, no un typeperf nuevo. Y un
    typeperf ya arrancado no ve instancias creadas despues (cabecera fija): al cambiar el PID hay
    que relanzarlo. Y tambien con el MISMO PID si la cabecera llego sin su instancia
    (`missing_instance`): pasa si typeperf arranca antes de que el proceso cree su contexto CUDA.
    """

    def __init__(
        self,
        pid: int,
        luid: str,
        *,
        interval: int = 1,
        popen: Callable[..., Any] = subprocess.Popen,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.pid = pid
        self.luid = luid
        self.process_gone = False
        self.missing_instance = False
        self._clock = clock
        self._lock = threading.Lock()
        self._latest: VramReading | None = None
        self._latest_at: float | None = None
        options: dict[str, Any] = {}
        if sys.platform == "win32":
            options["creationflags"] = subprocess.CREATE_NO_WINDOW
        # La ruta con comodin pid_<pid>_* es la que se verifico; el LUID se filtra al parsear.
        self.command = [
            "typeperf",
            rf"\GPU Process Memory(pid_{pid}_*)\Dedicated Usage",
            rf"\GPU Process Memory(pid_{pid}_*)\Shared Usage",
            "-si",
            str(max(1, interval)),
        ]
        self._process = popen(
            autostart.resolve_argv(self.command),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            encoding="mbcs" if sys.platform == "win32" else "utf-8",
            errors="replace",
            **options,
        )
        self._thread = threading.Thread(target=self._read, daemon=True)
        self._thread.start()

    def _read(self) -> None:
        stdout = self._process.stdout
        if stdout is None:
            return
        columns: dict[int, str] | None = None
        for line in stdout:
            if columns is None:
                columns = parse_typeperf_header(line, self.pid, self.luid)
                if columns == {}:
                    # Cabecera sin la instancia del PID: este flujo ya no dara ninguna muestra.
                    self.missing_instance = True
                continue
            reading = parse_typeperf_sample(line, columns)
            if reading is None:
                continue
            with self._lock:
                if reading.process_gone:
                    self.process_gone = True
                    self._latest = None
                else:
                    self._latest = reading
                    self._latest_at = self._clock()

    def latest(self, max_age: float) -> VramReading | None:
        with self._lock:
            if self._latest is None or self._latest_at is None:
                return None
            if self._clock() - self._latest_at > max_age:
                return None
            return self._latest

    def close(self) -> None:
        try:
            self._process.terminate()
            self._process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self._process.kill()
        except OSError:
            # typeperf ya habia salido por su cuenta: no queda proceso que parar.
            pass
        self._thread.join(timeout=2.0)


class ProcessProbe:
    """Sonda de toda la tanda: resuelve el PID POR NOMBRE en cada lectura.

    Por nombre, y no por el `Popen` de quien lo lanzo: llama-swap relanza `llama-server.exe` al
    cambiar de modelo, y un lanzador intermedio —el `python.exe` de un venv, el `pythonw` del
    daemon— tiene otro PID que el proceso que de verdad carga la memoria (medido en la tarea 12).
    """

    def __init__(
        self,
        process_name: str,
        gpu_luid: str | None,
        *,
        find: Callable[[str], list[int]] = find_pids,
        read_memory: Callable[[int], tuple[int, int] | None] = read_process_memory,
        stream_factory: Callable[[int, str], Any] = TypeperfStream,
        vram_max_age: float = 2.5,
        clock: Callable[[], float] = time.monotonic,
        relaunch_after: float = 3.0,
    ) -> None:
        self.process_name = process_name
        self.gpu_luid = gpu_luid
        self.stream_error: str | None = None
        self._find = find
        self._read_memory = read_memory
        self._stream_factory = stream_factory
        self._vram_max_age = vram_max_age
        self._clock = clock
        # typeperf tarda 1,4-2,8 s en dar la cabecera: relanzarlo en cada muestra no la veria nunca.
        self._relaunch_after = relaunch_after
        self._stream_started_at = 0.0
        self._pid: int | None = None
        self._stream: Any = None

    def _switch(self, pid: int | None) -> None:
        if self._stream is not None:
            self._stream.close()
            self._stream = None
        self._pid = pid
        if pid is not None and self.gpu_luid:
            try:
                self._stream = self._stream_factory(pid, self.gpu_luid)
                self._stream_started_at = self._clock()
            except OSError as exc:
                # Sin typeperf no hay VRAM, y la corrida acaba con cero muestras de VRAM y anulada:
                # visible en el JSONL, en vez de un traceback a mitad de tanda.
                self.stream_error = f"{type(exc).__name__}: {exc}"

    def sample(self) -> ResourceSample:
        pids = self._find(self.process_name)
        if len(pids) > 1:
            # Protocolo §1.4: con dos llama-server vivos no hay forma fiable de saber cual mide.
            return ResourceSample(None, reason="multiple_processes")
        if not pids:
            if self._pid is not None:
                self._switch(None)
            return ResourceSample(None, reason="no_process")
        pid = pids[0]
        if pid != self._pid:
            self._switch(pid)
        elif (
            self._stream is not None
            and getattr(self._stream, "missing_instance", False)
            and self._clock() - self._stream_started_at >= self._relaunch_after
        ):
            # Tercer piloto de CP-3: el flujo del 2B arranco antes de que llama-server creara su
            # contexto CUDA, y como el PID no cambio en todo el bloque, 120 intentos se anularon
            # con cero muestras de VRAM. Con el mismo PID, se relanza.
            self._switch(pid)
        memory = self._read_memory(pid)
        vram = self._stream.latest(self._vram_max_age) if self._stream is not None else None
        return ResourceSample(
            pid,
            private_bytes=memory[0] if memory else None,
            working_set_bytes=memory[1] if memory else None,
            vram_dedicated_bytes=vram.dedicated_bytes if vram else None,
            vram_shared_bytes=vram.shared_bytes if vram else None,
            reason=None if memory else "no_access",
        )

    def close(self) -> None:
        self._switch(None)


def summarize_resources(
    samples: Sequence[ResourceSample], *, enabled: bool, vram_expected: bool
) -> dict[str, Any]:
    """Resumen por corrida, con el motivo de anulacion si lo hay.

    Una corrida con cero muestras se anula y se repite; no se publica vacia (protocolo §3.3). Y si
    el PID cambia a mitad, los picos mezclan dos procesos: tambien se anula (§3.2).
    """
    ram = [s for s in samples if s.private_bytes is not None]
    vram = [s for s in samples if s.vram_dedicated_bytes is not None]
    shared = [s.vram_shared_bytes for s in samples if s.vram_shared_bytes is not None]
    # En WDDM la privada incluye la VRAM reservada: solo la diferencia sigue a los expertos que viven
    # en RAM (protocolo CP-2b, P-13). Por muestra y solo con los dos datos: restar picos seria restar
    # lecturas de momentos distintos, y una VRAM ausente no es cero.
    host = [
        s.private_bytes - s.vram_dedicated_bytes
        for s in samples
        if s.private_bytes is not None and s.vram_dedicated_bytes is not None
    ]
    pids = sorted({s.pid for s in samples if s.pid is not None})
    annul: str | None = None
    if enabled:
        if any(s.reason == "multiple_processes" for s in samples):
            annul = "multiple_processes"
        elif len(pids) > 1:
            annul = "process_changed"
        elif not ram:
            annul = "zero_ram_samples"
        elif vram_expected and not vram:
            annul = "zero_vram_samples"
    return {
        "enabled": enabled,
        "pids": pids,
        # El primero y el ultimo, en orden: `pids` va ordenado y pierde cual vino antes, que es
        # justo lo que necesita el estado termico (§5.3).
        "pid_first": samples[0].pid if samples else None,
        "pid_last": next((s.pid for s in reversed(samples) if s.pid is not None), None),
        "samples": len(samples),
        "ram_samples": len(ram),
        "vram_samples": len(vram),
        "private_bytes_before": samples[0].private_bytes if samples else None,
        "private_bytes_after": samples[-1].private_bytes if samples else None,
        "private_bytes_peak": max((s.private_bytes or 0) for s in ram) if ram else None,
        "working_set_bytes_peak": max(
            (s.working_set_bytes for s in samples if s.working_set_bytes is not None),
            default=None,
        ),
        "vram_dedicated_bytes_peak": max((s.vram_dedicated_bytes or 0) for s in vram)
        if vram
        else None,
        "host_private_bytes_peak": max(host) if host else None,
        # Primera y pico por separado: `Shared Usage` que CRECE invalida CP-1 y todo el tramo
        # desde el ultimo CP-1 en verde, no solo esta corrida (§3.2). Lo decide el analisis.
        "vram_shared_bytes_first": shared[0] if shared else None,
        "vram_shared_bytes_peak": max(shared) if shared else None,
        "annul": annul,
    }


class ResourceSampler:
    """Lectura sincrona al entrar y al salir, y en continuo entre medias.

    Asi una corrida de menos de un segundo nunca se queda sin ninguna muestra (protocolo §3.3).
    """

    def __init__(self, probe: ProcessProbe | None, interval: float = 0.25) -> None:
        self.probe = probe
        self.interval = interval
        self.samples: list[ResourceSample] = []
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def _take(self) -> None:
        if self.probe is None:
            return
        try:
            self.samples.append(self.probe.sample())
        except OSError as exc:
            self.samples.append(ResourceSample(None, reason=f"error:{type(exc).__name__}"))

    def __enter__(self) -> Self:
        if self.probe is None:
            return self
        self._take()

        def loop() -> None:
            while not self._stop.wait(self.interval):
                self._take()

        self._thread = threading.Thread(target=loop, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *_args: object) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5.0)
            self._take()

    def summary(self) -> dict[str, Any]:
        return summarize_resources(
            self.samples,
            enabled=self.probe is not None,
            vram_expected=bool(self.probe and self.probe.gpu_luid),
        )


def _root_url(base_url: str) -> str:
    clean = base_url.rstrip("/")
    return clean.removesuffix("/v1")


def _build_probe(args: argparse.Namespace) -> ProcessProbe | None | int:
    """La sonda pedida, `None` si no se pidio, o un exit code si no se puede montar."""
    if not args.probe_process:
        return None
    if not probe_supported():
        print(t("cli.benchmark.probe_windows_only"))
        return 2
    luid = args.gpu_luid or resolve_gpu_luid()
    if not luid:
        print(t("cli.benchmark.gpu_luid_ambiguous"))
        return 2
    return ProcessProbe(args.probe_process, luid)


CONTENT_MARKER = "{CONTENIDO}"
#: `off` plus the product's enum (REQ-020): one copy, the one of `backend_params`.
REASONING_EFFORTS = ("off",) + backend_params.REASONING_EFFORTS
_IMAGE_MIME = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
}
_ROLES = ("mechanical", "long", "code", "vision")
_EFFORTS_OR_NONE = (None, *REASONING_EFFORTS)


def _reasoning_values(effort: str | None, budget: int | None) -> dict[str, Any]:
    """The role values that production would hold for this effort (REQ-020, REQ-011).

    `off` is `enable_thinking: false`; any other level turns thinking on with its budget and sends
    the level as `reasoning_effort`. Without a budget production would not turn it on, so that is
    an error here instead of a silently different measurement. Both errors carry only the value:
    `reasoning_problem` gives the operator the catalog text before the first call, so reaching
    them is a bug of the caller.
    """
    if effort is None:
        return {}
    if effort not in REASONING_EFFORTS:
        raise ValueError(effort)
    if effort == "off":
        return {"enable_thinking": False}
    if budget is None:
        raise ValueError(effort)
    return {"enable_thinking": True, "reasoning_budget_tokens": budget, "reasoning_effort": effort}


def reasoning_kwargs(effort: str | None, budget: int | None = None) -> dict[str, Any]:
    """The body keys for the requested reasoning, the same ones production sends.

    `off` -> `chat_template_kwargs: {"enable_thinking": false}`; another level ->
    `chat_template_kwargs: {"enable_thinking": true}` plus `reasoning_effort` and
    `reasoning_budget_tokens` at the root; `None` -> nothing. They come from
    `backend_params.to_body`, so the benchmark and production cannot drift apart. Before, a level
    went as a template variable only and never turned thinking on in Qwen3-style templates.
    """
    values = _reasoning_values(effort, budget)
    if not values:
        return {}
    _overrides, extra = backend_params.to_body(values, tool_temperature=0.0, tool_max_tokens=0)
    return extra


def effective_reasoning(
    case: CorpusCase, model_effort: str | None
) -> tuple[str | None, str | None]:
    """Precedencia caso > modelo (§4.7): el mismo modelo corre casos de resumir, donde hay que
    apagarle el razonamiento, y de codigo, donde no. Con un solo valor se mediria mal uno de los dos."""
    if case.raw.get("reasoning_effort"):
        return case.raw["reasoning_effort"], "case"
    if model_effort:
        return model_effort, "model"
    return None, None


def build_payload(
    case: CorpusCase,
    model: str,
    seed: int,
    reasoning_effort: str | None,
    *,
    reasoning_budget: int | None = None,
    max_tokens: int | None = None,
    source: bytes | None = None,
) -> dict[str, Any]:
    """La peticion de produccion para ese caso, con SU temperatura y la semilla de la corrida.

    La temperatura es la que capturo el constructor de la tool real (P-12, 2026-09-14): con
    temperatura 0 y `-np 1` las tres corridas salian identicas byte a byte y la banda de ruido no
    medía nada. La semilla la varia el llamador por corrida, asi que sigue siendo reproducible.

    `system` y `user_template` son los que capturo el constructor de la tool real. En imagen, el
    payload lleva `image_url` igual que `local_describe_image`: sin eso el rol `vision` no se podia
    medir en absoluto. `source` sustituye la entrada (la imagen de control de CP-3).

    The reasoning keys go as production builds them (`backend_params.to_body`): with thinking on,
    the budget is added to the case cap, never substituted (REQ-020).
    """
    raw = case.raw
    data = case.source if source is None else source
    user: Any
    if case.media_type == "image":
        mime = _IMAGE_MIME[Path(case.source_file).suffix.lower()]
        encoded = base64.b64encode(data).decode("ascii")
        user = [
            {"type": "text", "text": raw["user_template"]},
            {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{encoded}"}},
        ]
    else:
        # Lo que ve el modelo en produccion: `_read_input` lee con read_text, que normaliza \r\n.
        content = data.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
        user = raw["user_template"].replace(CONTENT_MARKER, content, 1)
    payload: dict[str, Any] = {
        "model": model,
        "messages": [
            {"role": "system", "content": raw["system"]},
            {"role": "user", "content": user},
        ],
        "max_tokens": int(max_tokens or raw["max_tokens"]),
        "temperature": float(raw["temperature"]),
        "seed": seed,
        "stream": False,
    }
    if raw.get("response_format"):
        payload["response_format"] = raw["response_format"]
    values = _reasoning_values(reasoning_effort, reasoning_budget)
    if values:
        overrides, extra = backend_params.to_body(
            values,
            tool_temperature=payload["temperature"],
            tool_max_tokens=payload["max_tokens"],
        )
        payload.update(overrides)
        payload.update(extra)
    return payload


def _reasoning_budget(text: str) -> int:
    """`--reasoning-budget N`: an integer in the product range (1-8192), the same rule as the file."""
    try:
        value = int(text)
    except ValueError:
        value = None
    if value is None or not backend_params.validate_value("reasoning_budget_tokens", value)[0]:
        raise argparse.ArgumentTypeError(
            t(
                "cli.benchmark.bad_reasoning_budget",
                minimum=backend_params.BUDGET_MIN,
                maximum=backend_params.BUDGET_MAX,
            )
        )
    return value


def reasoning_problem(
    cases: Sequence[CorpusCase], option_effort: str | None, budget: int | None
) -> str | None:
    """Why the run cannot start, as a text for the operator, or None (REQ-020).

    Checked before the first call to the backend: an effort outside the enum, or an effective
    effort other than `off` without `--reasoning-budget`, wherever it comes from (case or option).
    """
    unknown = [
        case.id
        for case in cases
        if effective_reasoning(case, option_effort)[0] not in _EFFORTS_OR_NONE
    ]
    if unknown:
        return t(
            "cli.benchmark.unknown_reasoning_effort",
            cases=", ".join(unknown),
            allowed=", ".join(REASONING_EFFORTS),
        )
    if budget is None:
        without_budget = [
            case.id
            for case in cases
            if effective_reasoning(case, option_effort)[0] not in (None, "off")
        ]
        if without_budget:
            return t("cli.benchmark.reasoning_without_budget", cases=", ".join(without_budget))
    return None


def active_role_params() -> dict[str, list[str]]:
    """The keys each role would send in production, names only (REQ-020).

    The benchmark does not apply `backend-params.json` nor the variable: it records that they were
    there, so a measurement taken while a role had parameters can be told apart.
    """
    active: dict[str, list[str]] = {}
    for role in backend_params.ROLES:
        keys = list(backend_params.effective(role).values)
        if keys:
            active[role] = keys
    return active


def is_context_rejection(status: int, body: str) -> bool:
    """El prompt no cabe en el contexto del modelo: una clase propia, ni mala calidad ni descartada.

    En julio estos se contaron como fallos del modelo y descartaron uno bueno (§3.5). El tipo
    `exceed_context_size_error` esta en `llama-server-impl.dll` de b9925; que la respuesta real lo
    traiga se confirma con los sondeos de techo, y el cuerpo del error se guarda por si hay que
    reclasificar.
    """
    return status == 400 and "exceed_context_size_error" in body


@dataclass
class Attempt:
    outcome: str
    text: str = ""
    finish_reason: str | None = None
    usage: dict[str, Any] = field(default_factory=dict)
    timings: dict[str, Any] = field(default_factory=dict)
    reasoning_chars: int = 0
    error: str | None = None
    error_body: str | None = None


def _unexpected(kind: str, body: str) -> Attempt:
    """Respuesta sin la forma de OpenAI. `error` es un valor de máquina del JSONL, sin idioma."""
    return Attempt("error", error=f"unexpected_response: {kind}", error_body=body[:500])


def post_attempt(client: httpx2.Client, url: str, payload: dict[str, Any]) -> Attempt:
    try:
        response = client.post(url, json=payload)
    except httpx2.HTTPError as exc:
        return Attempt("error", error=f"{type(exc).__name__}: {exc}")
    body = response.text
    if response.status_code >= 400:
        outcome = (
            "context_rejection" if is_context_rejection(response.status_code, body) else "error"
        )
        return Attempt(outcome, error=f"http_{response.status_code}", error_body=body.strip()[:500])
    try:
        data = response.json()
        choice = data["choices"][0]
        message = choice["message"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        return _unexpected(type(exc).__name__, body)
    if not isinstance(message, dict):
        return _unexpected("TypeError", body)
    content = message.get("content")
    reasoning = str(message.get("reasoning_content") or "")
    finish = choice.get("finish_reason")
    text = content if isinstance(content, str) else ""
    error = None
    if finish == "length" and not text.strip() and reasoning.strip():
        # Se gasto max_tokens pensando y no contesto: es configuracion, no calidad (§4.7 punto 4),
        # la misma clase que ya da `failures.py`. Repetirlo con mas tokens taparia el problema.
        outcome = failures.FailureClass.CONFIGURATION.value
    elif finish == "length":
        outcome = "truncated"
    elif not isinstance(content, str):
        outcome, error = "error", "null_content"
    else:
        outcome = "ok"
    return Attempt(
        outcome,
        text=text,
        finish_reason=finish,
        usage=data.get("usage") or {},
        timings=data.get("timings") or {},
        reasoning_chars=len(reasoning),
        error=error,
    )


class ThermalTracker:
    """Fria solo la primera peticion tras cargar el modelo (protocolo §5.3).

    La senal de carga es el cambio de PID de `llama-server.exe` que ya sigue la sonda. Sin sonda
    no hay senal y el estado queda en `None`, en vez de inventarse: el runner de julio marcaba fria
    la primera corrida DE CADA CASO, e inflaba la banda de ruido con valores mal etiquetados.
    """

    def __init__(self) -> None:
        self._last_pid: int | None = None
        self._started = False

    def classify(self, resources: dict[str, Any]) -> str | None:
        pids = resources.get("pids") or []
        if not resources.get("enabled") or not pids:
            return None
        if not self._started:
            # Primera peticion de la invocacion: fria si el proceso aparecio durante ella.
            cold = resources.get("pid_first") is None
        else:
            cold = any(pid != self._last_pid for pid in pids)
        self._started = True
        self._last_pid = resources.get("pid_last") or self._last_pid
        return "cold" if cold else "hot"


MAX_ANNUL_RETRIES = 2


def _select_cases(corpus: Corpus, args: argparse.Namespace) -> list[CorpusCase]:
    cases = corpus.cases
    if args.case:
        unknown = set(args.case) - {case.id for case in cases}
        if unknown:
            raise ValueError(t("cli.benchmark.unknown_cases", cases=", ".join(sorted(unknown))))
        cases = [case for case in cases if case.id in set(args.case)]
    if args.role:
        cases = [case for case in cases if case.role in set(args.role)]
    return cases


def run_benchmark(args: argparse.Namespace) -> int:
    corpus_path = Path(args.cases)
    corpus = load_corpus(corpus_path)
    cases = _select_cases(corpus, args)
    control_source: bytes | None = None
    if args.input_control:
        control = next((c for c in corpus.controls if c["id"] == args.input_control), None)
        if control is None:
            print(t("cli.benchmark.no_such_control", control=repr(args.input_control)))
            return 2
        # Ya verificado por hash en load_corpus. Solo aplica a los casos que el control declara.
        control_source = (corpus_path.parent / "fuentes" / control["source_file"]).read_bytes()
        cases = [case for case in cases if case.id in control["para"]]
    if not cases:
        print(t("cli.benchmark.no_cases"))
        return 2
    without_prompt = [
        c.id for c in cases if not c.raw.get("system") or not c.raw.get("user_template")
    ]
    if without_prompt:
        print(t("cli.benchmark.cases_without_prompt", cases=", ".join(without_prompt)))
        return 2
    problem = reasoning_problem(cases, args.reasoning_effort, args.reasoning_budget)
    if problem:
        print(problem)
        return 2

    output = Path(args.output)
    if output.exists() and not args.append:
        print(t("cli.benchmark.output_exists", path=output))
        return 2

    probe = _build_probe(args)
    if isinstance(probe, int):
        return probe
    output.parent.mkdir(parents=True, exist_ok=True)

    base_url = (args.endpoint or config.BASE_URL).rstrip("/")
    metrics_url = f"{_root_url(base_url)}/metrics"
    headers = {"Content-Type": "application/json"}
    api_key = args.api_key or token_source.api_key()
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    failures = 0
    thermal = ThermalTracker()
    role_params_active = active_role_params()
    try:
        with (
            httpx2.Client(timeout=args.timeout, headers=headers, trust_env=False) as client,
            output.open("a", encoding="utf-8") as sink,
        ):
            for case in cases:
                source = control_source if control_source is not None else case.source
                effort, effort_source = effective_reasoning(case, args.reasoning_effort)
                thinking_on = effort not in (None, "off")
                budget = args.reasoning_budget if thinking_on else None
                for run in range(1, args.runs + 1):
                    # Semilla distinta por corrida y la misma en sus reintentos (P-12): con la
                    # temperatura de produccion, las corridas miden la variacion real del modelo.
                    run_seed = args.seed + run - 1
                    max_tokens = int(case.raw["max_tokens"])
                    attempt = 1
                    doubled = False
                    annul_retries = 0
                    retry_reason: str | None = None
                    while True:
                        payload = build_payload(
                            case,
                            args.model,
                            run_seed,
                            effort,
                            reasoning_budget=budget,
                            max_tokens=max_tokens,
                            source=source,
                        )
                        started = time.perf_counter()
                        with (
                            MetricsSampler(metrics_url, args.sample_interval, headers) as sampler,
                            ResourceSampler(probe, args.sample_interval) as resources,
                        ):
                            result = post_attempt(client, f"{base_url}/chat/completions", payload)
                        elapsed_ms = round((time.perf_counter() - started) * 1000)
                        resource_summary = resources.summary()
                        scored = case.kind == "quality" and result.outcome in ("ok", "truncated")
                        record: dict[str, Any] = {
                            "schema_version": 2,
                            "ts": datetime.now(UTC).isoformat(),
                            "label": args.label,
                            "model": args.model,
                            "variant": {
                                "quantization": args.quantization,
                                "context_size": args.context_size,
                                "n_cpu_moe": args.n_cpu_moe,
                                # Parte de la identidad de la medida (§5.2): con mmap el contador
                                # privado no ve los pesos, y §6 invalida un rol si difiere.
                                "load_mode": args.load_mode,
                                "llama_swap_version": args.llama_swap_version,
                                "llama_server_version": args.llama_server_version,
                                "reasoning_effort": effort,
                                "reasoning_effort_source": effort_source,
                                "reasoning_budget_tokens": budget,
                                # Names only (REQ-020): the benchmark does not apply them.
                                "role_params_active": role_params_active,
                                "probe_process": args.probe_process,
                                "gpu_luid": probe.gpu_luid if probe else None,
                            },
                            "case": case.id,
                            "role": case.role,
                            "kind": case.kind,
                            "provenance": case.provenance,
                            "input_variant": args.input_control,
                            "run": run,
                            "attempt": attempt,
                            # Por que existe este intento: None el primero, y si no «anulada»
                            # o «truncado». El analisis juzga la corrida por su ultimo intento.
                            "retry_reason": retry_reason,
                            "max_tokens": max_tokens,
                            "thermal_state": thermal.classify(resource_summary),
                            "seed": run_seed,
                            "temperature": payload["temperature"],
                            "input_bytes": len(source),
                            "input_sha256": hashlib.sha256(source).hexdigest(),
                            "latency_ms": elapsed_ms,
                            "outcome": result.outcome,
                            "ok": result.outcome == "ok",
                            "error": result.error,
                            "error_body": result.error_body,
                            "finish_reason": result.finish_reason,
                            "usage": result.usage,
                            "timings": result.timings,
                            "reasoning_chars": result.reasoning_chars,
                            "metrics_peak": sampler.peaks(),
                            "resources": resource_summary,
                            # Anulada por la sonda: se repite hasta MAX_ANNUL_RETRIES veces.
                            # Distinto de rechazo y de mala calidad.
                            "discarded": resource_summary["annul"] is not None,
                            "discarded_reason": resource_summary["annul"],
                            "score": score_output(
                                case.raw, result.text, result.finish_reason, repeated=doubled
                            )
                            if scored
                            else None,
                            "response_chars": len(result.text),
                            "response_sha256": hashlib.sha256(
                                result.text.encode("utf-8")
                            ).hexdigest(),
                        }
                        if args.save_responses:
                            record["response"] = result.text
                        sink.write(json.dumps(record, ensure_ascii=False) + "\n")
                        sink.flush()
                        if result.outcome == "error":
                            failures += 1
                        quality = (record["score"] or {}).get("quality")
                        annul = resource_summary["annul"]
                        print(
                            f"[{result.outcome}] {case.id} run={run} attempt={attempt} "
                            f"latency={elapsed_ms}ms quality={quality}"
                            + (f" annul={annul}" if annul else "")
                        )
                        # Todos los intentos quedan en el JSONL: un descarte silencioso seria
                        # indistinguible de un caso que no se corrio.
                        # Anulada: la medida no vale, asi que se repite con los mismos tokens. El
                        # comentario de antes decia que se repetia y no lo hacia: CP-3 dejo la
                        # primera corrida de cada modelo con 2 validas en vez de 3.
                        if annul is not None and annul_retries < MAX_ANNUL_RETRIES:
                            annul_retries += 1
                            attempt += 1
                            retry_reason = "voided"
                            continue
                        # Truncado se repite UNA vez con el doble de max_tokens (§4.7 punto 3); si
                        # vuelve a truncar, ya puntuo 0 arriba.
                        if result.outcome == "truncated" and case.kind == "quality" and not doubled:
                            doubled = True
                            attempt += 1
                            max_tokens *= 2
                            retry_reason = "truncated"
                            continue
                        break
    finally:
        if probe is not None:
            probe.close()
    return 1 if failures else 0


class _DeprecatedNCpuMoe(argparse.Action):
    """`--n-cpu-moe` (nombre viejo): guarda el valor y avisa de que solo etiqueta el resultado."""

    def __call__(self, parser, parsed, values, option_string=None):
        print(t("cli.benchmark.n_cpu_moe_deprecated"), file=sys.stderr)
        setattr(parsed, self.dest, values)


def add_parser(sub: argparse._SubParsersAction) -> None:
    parser = sub.add_parser(
        "benchmark",
        help=t("cli.help.benchmark._help"),
    )
    parser.add_argument("--model", required=True, help=t("cli.help.benchmark.model"))
    parser.add_argument("--label", required=True, help=t("cli.help.benchmark.label"))
    parser.add_argument(
        "--cases",
        required=True,
        help=t("cli.help.benchmark.cases"),
    )
    parser.add_argument("--case", action="append", help=t("cli.help.benchmark.case"))
    parser.add_argument(
        "--role", action="append", choices=_ROLES, help=t("cli.help.benchmark.role")
    )
    parser.add_argument(
        "--input-control",
        default=None,
        help=t("cli.help.benchmark.input_control"),
    )
    parser.add_argument(
        "--runs",
        type=int,
        default=5,
        # 5 y no 3 desde el tercer piloto de CP-3: con temperatura de produccion, una corrida mala
        # movia la mediana de 3 y ponia la dispersion en su maximo.
        help=t("cli.help.benchmark.runs"),
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help=t("cli.help.benchmark.seed"),
    )
    parser.add_argument("--quantization", default=None)
    parser.add_argument("--context-size", type=int, default=None)
    parser.add_argument(
        "--label-n-cpu-moe",
        dest="n_cpu_moe",
        type=int,
        default=None,
        help=t("cli.help.benchmark.label_n_cpu_moe"),
    )
    # Nombre viejo (una version mas): igual que el nuevo, pero avisa de que solo etiqueta.
    parser.add_argument(
        "--n-cpu-moe",
        dest="n_cpu_moe",
        type=int,
        default=None,
        action=_DeprecatedNCpuMoe,
        help=argparse.SUPPRESS,
    )
    parser.add_argument(
        "--load-mode",
        default=None,
        help=t("cli.help.benchmark.load_mode"),
    )
    parser.add_argument("--llama-swap-version", default=None)
    parser.add_argument("--llama-server-version", default=None)
    parser.add_argument(
        "--reasoning-effort",
        choices=REASONING_EFFORTS,
        default=None,
        help=t("cli.help.benchmark.reasoning_effort"),
    )
    parser.add_argument(
        "--reasoning-budget",
        type=_reasoning_budget,
        default=None,
        metavar="N",
        help=t("cli.help.benchmark.reasoning_budget"),
    )
    parser.add_argument("--endpoint", default=None, help=t("cli.help.benchmark.endpoint"))
    parser.add_argument("--api-key", default=None, help=argparse.SUPPRESS)
    parser.add_argument("--timeout", type=float, default=300.0)
    parser.add_argument("--sample-interval", type=float, default=0.25)
    parser.add_argument(
        "--probe-process",
        default=None,
        help=t("cli.help.benchmark.probe_process"),
    )
    parser.add_argument(
        "--gpu-luid",
        default=None,
        help=t("cli.help.benchmark.gpu_luid"),
    )
    parser.add_argument("--output", required=True, help=t("cli.help.benchmark.output"))
    parser.add_argument("--append", action="store_true")
    parser.add_argument(
        "--save-responses",
        action="store_true",
        help=t("cli.help.benchmark.save_responses"),
    )
    parser.set_defaults(func=run_benchmark)
