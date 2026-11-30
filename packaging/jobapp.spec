# PyInstaller spec for the jobapp executable.
#
#   uv sync --extra build
#   uv run pyinstaller packaging/jobapp.spec --noconfirm              # single file: dist/jobapp(.exe)
#   uv run pyinstaller packaging/jobapp.spec --noconfirm -- --onedir  # folder: dist/jobapp/ (faster start)
#
# The console window is kept on purpose: it shows the address and closing it quits the app.
import argparse
from pathlib import Path

import nicegui
from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

parser = argparse.ArgumentParser()
parser.add_argument("--onedir", action="store_true", help="build a folder instead of one file")
options = parser.parse_args()

ROOT = Path(SPECPATH).parent  # noqa: F821 (SPECPATH is injected by PyInstaller)
SRC = ROOT / "src" / "jobapp"
ICON = ROOT / "packaging" / "jobapp.ico"


def tree(source: Path, target: str) -> list[tuple[str, str]]:
    """Ship a directory as real files (Alembic and Jinja read them from disk)."""
    out = []
    for path in source.rglob("*"):
        if path.is_file() and "__pycache__" not in path.parts:
            rel_parent = path.relative_to(source).parent.as_posix()
            dest = target if rel_parent == "." else f"{target}/{rel_parent}"
            out.append((str(path), dest))
    return out


datas = [(str(Path(nicegui.__file__).parent), "nicegui")]
datas += tree(SRC / "db" / "migrations", "jobapp/db/migrations")
datas += tree(SRC / "generation" / "prompts", "jobapp/generation/prompts")
datas += tree(SRC / "export" / "fonts", "jobapp/export/fonts")
datas += tree(SRC / "resources", "jobapp/resources")
datas += tree(SRC / "ui" / "static", "jobapp/ui/static")
datas += tree(ROOT / "examples", "jobapp/_examples")
datas += collect_data_files("langdetect") + collect_data_files("docx")
for dist in ("nicegui", "anthropic", "google-genai", "ollama", "pydantic", "fastapi"):
    datas += copy_metadata(dist)

hiddenimports = [
    *collect_submodules("jobapp"),
    # imported lazily inside the provider adapters and posting normaliser
    "anthropic",
    "google.genai",
    "google.genai.types",
    "google.genai.errors",
    "ollama",
    "httpx",
    "langdetect",
    "alembic.ddl.sqlite",
    "sqlalchemy.dialects.sqlite",
]

a = Analysis(  # noqa: F821
    [str(ROOT / "packaging" / "launcher.py")],
    pathex=[str(ROOT / "src")],
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "pytest", "hypothesis", "IPython", "matplotlib", "webview"],
    noarchive=False,
)
pyz = PYZ(a.pure)  # noqa: F821

exe_options = {
    "name": "jobapp",
    "console": True,
    "icon": str(ICON) if ICON.exists() else None,
    "upx": False,
    "debug": False,
    "strip": False,
}

if options.onedir:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, **exe_options)  # noqa: F821
    coll = COLLECT(exe, a.binaries, a.datas, name="jobapp", upx=False)  # noqa: F821
else:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], runtime_tmpdir=None, **exe_options)  # noqa: F821
