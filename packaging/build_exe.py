"""Keep dist/jobapp(.exe) in sync with the source code.

Rebuilds the PyInstaller executable whenever anything that goes into it changed since the last
build (app code, packaging files, examples, dependencies), and does nothing otherwise. The git
hooks (see .pre-commit-config.yaml) call this after every commit, merge/pull, checkout and
rebase, so the executable is always up to date. Run it by hand with:

    python packaging/build_exe.py           # rebuild only if something changed
    python packaging/build_exe.py --force   # always rebuild

Set JOBAPP_SKIP_EXE_BUILD=1 to skip the automatic rebuild for one git command.
Only the standard library is used so any Python can start it; PyInstaller itself runs with the
project's virtual environment (.venv) or, failing that, `uv run --extra build`.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXE_NAME = "jobapp.exe" if os.name == "nt" else "jobapp"
FINGERPRINT_FILE = ".jobapp-build-fingerprint"
# Everything that ends up in (or decides the contents of) the executable.
INPUTS = ("src/jobapp", "frontend", "packaging", "examples", "pyproject.toml", "uv.lock")
IGNORED_DIRS = {
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "node_modules",
}
IGNORED_SUFFIXES = {".pyc", ".pyo", ".tsbuildinfo"}


def log(message: str) -> None:
    print(f"[build-exe] {message}", flush=True)


def source_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for entry in INPUTS:
        path = root / entry
        if path.is_file():
            files.append(path)
        elif path.is_dir():
            files.extend(
                p
                for p in path.rglob("*")
                if p.is_file()
                and p.suffix not in IGNORED_SUFFIXES
                and not IGNORED_DIRS.intersection(p.relative_to(root).parts)
            )
    return sorted(files)


def fingerprint(root: Path) -> str:
    digest = hashlib.sha256()
    for path in source_files(root):
        digest.update(path.relative_to(root).as_posix().encode())
        digest.update(b"\0")
        # Normalise line endings so a checkout with different autocrlf settings isn't a "change".
        digest.update(path.read_bytes().replace(b"\r\n", b"\n"))
        digest.update(b"\0")
    return digest.hexdigest()


def is_up_to_date(root: Path, current: str) -> bool:
    dist = root / "dist"
    stamp = dist / FINGERPRINT_FILE
    if not (dist / EXE_NAME).exists() or not stamp.exists():
        return False
    return stamp.read_text(encoding="utf-8").strip() == current


def rebase_in_progress(root: Path) -> bool:
    git_dir = root / ".git"
    return (git_dir / "rebase-merge").exists() or (git_dir / "rebase-apply").exists()


def exe_is_locked(exe: Path) -> bool:
    """A running executable cannot be overwritten on Windows."""
    if not exe.exists():
        return False
    try:
        with exe.open("r+b"):
            pass
    except PermissionError:
        return True
    return False


def pyinstaller_command(root: Path) -> list[str]:
    venv_python = root / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    for python in (venv_python, Path(sys.executable)):
        if not python.exists():
            continue
        probe = subprocess.run(
            [str(python), "-c", "import PyInstaller, jobapp"], capture_output=True, cwd=root
        )
        if probe.returncode == 0:
            return [str(python), "-m", "PyInstaller"]
    uv = shutil.which("uv")
    if uv:
        return [uv, "run", "--extra", "build", "pyinstaller"]
    raise RuntimeError(
        "PyInstaller is not available. Install it with `uv sync --extra build` "
        "(or `pip install -e .[build]` inside .venv)."
    )


def build(root: Path) -> None:
    frontend = root / "frontend"
    npm = shutil.which("npm")
    if npm:
        log("Building the React frontend...")
        subprocess.run([npm, "ci"], cwd=frontend, check=True)
        subprocess.run([npm, "run", "build"], cwd=frontend, check=True)
    elif not (root / "src" / "jobapp" / "frontend_dist" / "index.html").is_file():
        raise RuntimeError(
            "npm is unavailable and no prebuilt React assets were found. "
            "Install Node.js 22+ and run `npm ci && npm run build` in frontend/."
        )
    dist = root / "dist"
    exe = dist / EXE_NAME
    command = [
        *pyinstaller_command(root),
        str(root / "packaging" / "jobapp.spec"),
        "--noconfirm",
        "--distpath",
        str(dist),
        "--workpath",
        str(root / "build"),
    ]
    log("Building the executable (this takes a minute or two)...")
    subprocess.run(command, cwd=root, check=True)
    log("Smoke test: jobapp --help")
    subprocess.run([str(exe), "--help"], cwd=root, check=True, capture_output=True, timeout=300)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--force", action="store_true", help="rebuild even if nothing changed")
    args = parser.parse_args(argv)

    if os.environ.get("JOBAPP_SKIP_EXE_BUILD") and not args.force:
        log("Skipped (JOBAPP_SKIP_EXE_BUILD is set).")
        return 0
    if rebase_in_progress(ROOT) and not args.force:
        log("Rebase in progress; the executable is rebuilt when it finishes.")
        return 0

    current = fingerprint(ROOT)
    if not args.force and is_up_to_date(ROOT, current):
        log(f"dist/{EXE_NAME} is up to date.")
        return 0

    exe = ROOT / "dist" / EXE_NAME
    if exe_is_locked(exe):
        log(f"dist/{EXE_NAME} is running. Close it and run: python packaging/build_exe.py")
        return 1
    try:
        build(ROOT)
    except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
        log(f"Build FAILED: {exc}")
        return 1
    (ROOT / "dist" / FINGERPRINT_FILE).write_text(fingerprint(ROOT) + "\n", encoding="utf-8")
    log(f"dist/{EXE_NAME} rebuilt and up to date.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
