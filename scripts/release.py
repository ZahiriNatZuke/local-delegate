"""Publica una versión: crea la GitHub Release en borrador y el tag que dispara `publish.yml`.

Uso:

    uv run python scripts/release.py 0.12.3
    uv run python scripts/release.py 0.12.3 --dry-run

Por qué existe: el tag es el disparador de todo el release, pero crearlo a mano deja fuera la
GitHub Release, que `publish.yml` **no** crea (le adjunta los ficheros, ya firmados, y la publica al
final: con las releases inmutables de GitHub, después no se puede tocar). Aquí va
todo en un comando.

El tag se crea con TU credencial, y por eso sí dispara `publish.yml`. Un tag
empujado por un workflow con el `GITHUB_TOKEN` no dispararía nada: GitHub lo bloquea para evitar
bucles entre workflows. De ahí que esto sea un script local y no una acción.

Las comprobaciones previas no son adorno: **PyPI es inmutable**. Publicar con la versión mal puesta
en `server.json` no se puede deshacer, solo se tapa con otra versión. Todas se hacen antes de tocar
nada remoto.
"""

import argparse
import importlib.util
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", **kw)


def _failure(msg: str) -> None:
    print(f"ERROR: {msg}", file=sys.stderr)
    sys.exit(1)


def _declared_versions() -> dict[str, str]:
    """Los tres sitios que `check-version` de publish.yml compara contra el tag."""
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    server = json.loads((ROOT / "server.json").read_text(encoding="utf-8"))
    return {
        "pyproject.toml": pyproject["project"]["version"],
        "server.json": server["version"],
        "server.json/packages[0]": server["packages"][0]["version"],
    }


def _changelog_notes(version: str) -> str:
    """Extrae la sección `## [X.Y.Z]` hasta la siguiente cabecera de versión."""
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    pattern = rf"^## \[{re.escape(version)}\].*?$(.*?)(?=^## \[)"
    match = re.search(pattern, text, re.MULTILINE | re.DOTALL)
    if not match:
        _failure(
            f"CHANGELOG.md no tiene una sección `## [{version}]`. "
            "El release se documenta antes de publicarse, no después."
        )
    return match.group(1).strip()


def _open_sdd_changes(root: Path | None = None) -> list[tuple[str, str]]:
    """Cambios SDD de `.sdd/changes/` que no están en `closed`, como (slug, estado).

    Un cambio terminado que nadie cierra se queda en `verifying` para siempre y el tablero miente.
    Un `state.json` ilegible o ausente también cuenta: es justo el que hay que mirar.
    """
    changes = (root or ROOT) / ".sdd" / "changes"
    if not changes.is_dir():
        return []
    pending = []
    for folder in sorted(p for p in changes.iterdir() if p.is_dir()):
        state_file = folder / "state.json"
        try:
            status = json.loads(state_file.read_text(encoding="utf-8")).get("status")
        except FileNotFoundError:
            status = "sin state.json"
        except (OSError, ValueError, AttributeError):
            status = "state.json ilegible"
        if status != "closed":
            pending.append((folder.name, str(status)))
    return pending


def _warn_open_sdd_changes(root: Path | None = None) -> None:
    """Aviso, no bloqueo: un SDD abierto no impide publicar, pero se ve antes de hacerlo."""
    pending = _open_sdd_changes(root)
    if not pending:
        return
    print(f"AVISO: {len(pending)} cambios SDD sin cerrar en .sdd/changes/:")
    for slug, status in pending:
        print(f"  SDD sin cerrar: {slug} ({status})")
    print(
        "  Si su trabajo ya está mezclado y publicado, ciérralos con `personal-harness sdd approve`"
        " y `personal-harness sdd transition` hasta `closed`; si no, déjalos como están."
    )


def _stale_generated(version: str, root: Path = ROOT) -> list[str]:
    """Huellas de los hooks y capturas del README que no son de `version` (SDD ci-root-cause).

    Aquí no se regeneran: `release.py` corre sobre `main` ya mezclado y exige que local y remoto
    coincidan, así que lo regenerado quedaría fuera de lo publicado. Las regenera
    `bump_version.py <versión>`, en el PR de release; esto solo se niega a publicar sin ellas.
    """
    spec = importlib.util.spec_from_file_location(
        "_release_check_local", root / "scripts" / "check_local.py"
    )
    check_local = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(check_local)
    stale = [f"huella vieja del hook {name}" for name in sorted(check_local.stale_boundaries(root))]
    stale += [
        f"{name} es de la {found}"
        for name, found in sorted(check_local.stale_captures(root, version).items())
    ]
    return stale


# Lo que nunca debe viajar en el sdist: ficheros ignorados por git o
# que no son del paquete (`.claude/`, el `register.js` que genera la rueda, `docs/launch/` y
# `docs/assets/`). `pyproject.toml` ya los excluye; esto es el cinturón por si un build en un
# worktree o con ficheros ignorados los vuelve a meter.
SDIST_FORBIDDEN = (
    ".claude/",
    "docs/launch/",
    "docs/assets/",
    "claude-plugin/local-delegate/register.js",
)


def _forbidden_in_sdist(sdist: Path) -> list[str]:
    """Miembros del sdist que caen en `SDIST_FORBIDDEN`."""
    with tarfile.open(sdist, "r:gz") as tar:
        names = tar.getnames()
    found = []
    for name in names:
        rest = name.split("/", 1)[-1]  # sin el directorio raíz `paquete-versión/`
        if any(rest.startswith(f) or rest.endswith(f) for f in SDIST_FORBIDDEN):
            found.append(name)
    return sorted(found)


def _ignored_in_package(root: Path = ROOT) -> list[str]:
    """Ficheros ignorados por git dentro de `src/` que irían al paquete (S-1, T88).

    Los `.pyc` y `register.js` (que genera el hook de la rueda) son ignorados esperados.
    """
    result = _run(
        ["git", "ls-files", "--others", "--ignored", "--exclude-standard", "--", "src/"],
        cwd=root,
    )
    if result.returncode != 0:
        _failure(f"`git ls-files` falló:\n{result.stderr}")
    expected = ("__pycache__/", ".pyc", "/register.js")
    return sorted(
        line
        for line in result.stdout.splitlines()
        if line.strip() and not any(e in line or line.endswith(e) for e in expected)
    )


def _bilingual_docs_failures(root: Path = ROOT) -> list[str]:
    """Run the strict bilingual-docs check (README and wiki in Spanish and English, REQ-039)."""
    spec = importlib.util.spec_from_file_location(
        "check_bilingual_docs", root / "scripts" / "check_bilingual_docs.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.check(root)


def _release_gate_failures(root: Path = ROOT) -> str | None:
    """Corre la puerta de `profiles.json` (hashes reales y URLs verificadas); texto del fallo o None."""
    env = {**os.environ, "LOCAL_DELEGATE_RELEASE_GATE": "1"}
    result = _run(
        [
            sys.executable,
            "-m",
            "pytest",
            "tests/test_setup_local.py::test_release_gate_no_pending_hashes_in_profiles",
            "-q",
            "-p",
            "no:cacheprovider",
        ],
        cwd=root,
        env=env,
    )
    if result.returncode == 0:
        return None
    return (result.stdout + result.stderr).strip()[-1500:] or "la puerta no dio salida"


def _checks(version: str) -> None:
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        _failure(f"la versión '{version}' no tiene forma X.Y.Z")

    declared = _declared_versions()
    desalineadas = {k: v for k, v in declared.items() if v != version}
    if desalineadas:
        detail = ", ".join(f"{k}={v}" for k, v in desalineadas.items())
        _failure(
            f"hay archivos que no declaran {version}: {detail}\n"
            f"       Ejecuta antes:  uv run python scripts/bump_version.py {version}"
        )

    stale = _stale_generated(version)
    if stale:
        _failure(
            "lo generado no es de esta versión:\n       "
            + "\n       ".join(stale)
            + "\n       Ejecuta antes, en el PR de release:  uv run python scripts/bump_version.py "
            f"{version}  (regenera huellas y capturas)"
        )

    doc_failures = _bilingual_docs_failures()
    if doc_failures:
        _failure(
            "la documentación no está completa en español e inglés:\n       "
            + "\n       ".join(doc_failures)
            + "\n       Compruébalo con:  uv run python scripts/check_bilingual_docs.py"
        )

    gate = _release_gate_failures()
    if gate is not None:
        _failure(
            "la puerta de `resources/setup/profiles.json` falla (hashes PENDING o URLs sin "
            f"verificar):\n{gate}"
        )

    branch = _run(["git", "rev-parse", "--abbrev-ref", "HEAD"]).stdout.strip()
    if branch != "main":
        _failure(f"estás en la rama '{branch}'. El release sale de `main`.")

    # `main` está protegida: si local y remoto difieren, lo publicado no sería lo revisado.
    _run(["git", "fetch", "origin", "main"])
    local = _run(["git", "rev-parse", "HEAD"]).stdout.strip()
    remote = _run(["git", "rev-parse", "origin/main"]).stdout.strip()
    if local != remote:
        _failure("`main` local y `origin/main` no coinciden. Haz pull (o push) antes de publicar.")

    if _run(["git", "tag", "-l", f"v{version}"]).stdout.strip():
        _failure(f"el tag v{version} ya existe en local.")

    already_published = _run(["gh", "release", "view", f"v{version}", "--json", "tagName"])
    if already_published.returncode == 0:
        _failure(f"la release v{version} ya existe en GitHub.")


def _create_release(version: str, notes: str) -> str:
    """The draft with the notes and then the tag, which is what starts `publish.yml`. Returns the
    address of the draft.

    A draft, because GitHub does not let anybody touch a published release when they are immutable:
    the workflow attaches the files and publishes it at the end. The tag is made here, with the
    credential of the owner, since a draft does not make it.
    """
    tag = f"v{version}"
    commit = _run(["git", "rev-parse", "HEAD"], cwd=ROOT).stdout.strip()
    # Fichero temporal porque `gh` no lee las notas de stdin.
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as f:
        f.write(notes)
        notes_path = f.name
    try:
        draft = _run(
            ["gh", "release", "create", tag, "--draft", "--target", commit]
            + ["--title", tag, "--notes-file", notes_path],
            cwd=ROOT,
        )
    finally:
        Path(notes_path).unlink(missing_ok=True)
    if draft.returncode != 0:
        _failure(f"`gh release create` falló:\n{draft.stderr}")

    made = _run(
        ["gh", "api", "repos/{owner}/{repo}/git/refs"]
        + ["-f", f"ref=refs/tags/{tag}", "-f", f"sha={commit}"],
        cwd=ROOT,
    )
    if made.returncode != 0:
        _failure(
            f"no se pudo crear el tag {tag}, así que no se publica nada:\n{made.stderr}\n"
            f"Queda un borrador; bórralo antes de repetir:  gh release delete {tag}"
        )
    return draft.stdout.strip()


def main() -> int:
    parser = argparse.ArgumentParser(description="Crea la GitHub Release y dispara la publicación.")
    parser.add_argument("version", help="versión a publicar, en formato X.Y.Z")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="comprueba todo y enseña el plan, sin crear nada",
    )
    args = parser.parse_args()
    version = args.version.lstrip("v")

    _checks(version)
    notes = _changelog_notes(version)

    print(f"Versión {version} coherente en los tres archivos, `main` al día, tag libre.")
    print(f"Notas tomadas del CHANGELOG ({len(notes.splitlines())} líneas).")
    _warn_open_sdd_changes()

    if args.dry_run:
        print("\n--dry-run: no se crea nada. Se haría:")
        print("  1. uv build (solo para comprobarlo)")
        print(f"  2. gh release create v{version} --draft, y el tag v{version}")
        print("  3. el tag dispara publish.yml -> PyPI -> registro MCP")
        print("  4. publish.yml adjunta los ficheros firmados al borrador y lo publica")
        return 0

    ignored = _ignored_in_package()
    if ignored:
        _failure(
            "hay ficheros ignorados por git dentro de src/ que acabarían en el paquete; "
            f"quítalos antes de construir: {', '.join(ignored[:10])}"
        )

    print("\nConstruyendo wheel y sdist...")
    build = _run(["uv", "build"], cwd=ROOT)
    if build.returncode != 0:
        _failure(f"`uv build` falló:\n{build.stderr}")

    artifacts = sorted(str(p) for p in (ROOT / "dist").glob(f"*{version}*"))
    if not artifacts:
        _failure(f"`uv build` no dejó artefactos de {version} en dist/")
    print(f"Artefactos: {', '.join(Path(a).name for a in artifacts)}")

    for sdist in (Path(a) for a in artifacts if a.endswith(".tar.gz")):
        extra = _forbidden_in_sdist(sdist)
        if extra:
            _failure(
                f"el sdist {sdist.name} lleva ficheros que no son del paquete "
                f"(¿build con ficheros ignorados por git?): {', '.join(extra[:5])}"
            )

    # La Release nace sin adjuntos: `publish.yml` le pone el wheel y el sdist que subió a PyPI, ya
    # firmados. Los de aquí tienen otra huella y solo sirven para comprobar que el build sale bien.
    address = _create_release(version, notes)

    print(f"\nRelease en borrador: {address}")
    print("El tag ya disparó publish.yml (check-version -> pypi -> mcp-registry),")
    print("que le adjunta los ficheros firmados y la publica al final.")
    print(
        "Seguimiento:  gh run watch $(gh run list --workflow publish.yml --limit 1 --json databaseId -q '.[0].databaseId') --exit-status"
    )
    print("\nOjo al verificar: PyPI sirve el índice con caché y puede anunciar la versión")
    print("anterior durante unos minutos. Si compruebas demasiado pronto, verás la vieja.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
