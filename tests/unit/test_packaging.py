from __future__ import annotations

import importlib.util
import socket
import sys
from pathlib import Path
from types import ModuleType

import pytest

from jobapp.api.app import find_free_port
from jobapp.config import _env_files


def _load_build_exe() -> ModuleType:
    path = Path(__file__).resolve().parents[2] / "packaging" / "build_exe.py"
    spec = importlib.util.spec_from_file_location("build_exe", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_find_free_port_skips_busy_port() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        port = busy.getsockname()[1]
        assert find_free_port(port, port + 20) != port


def test_find_free_port_reports_exhausted_range() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        port = busy.getsockname()[1]
        with pytest.raises(OSError, match="--port"):
            find_free_port(port, port)


def test_packaged_app_reads_env_next_to_executable(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    assert _env_files() == (Path(".env"),)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "jobapp.exe"))
    assert _env_files() == (tmp_path.resolve() / ".env", Path(".env"))


def test_exe_rebuild_is_triggered_only_by_source_changes(tmp_path: Path) -> None:
    build_exe = _load_build_exe()
    app_file = tmp_path / "src" / "jobapp" / "app.py"
    app_file.parent.mkdir(parents=True)
    app_file.write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / build_exe.EXE_NAME).write_bytes(b"exe")

    built = build_exe.fingerprint(tmp_path)
    assert not build_exe.is_up_to_date(tmp_path, built)  # never built before
    (dist / build_exe.FINGERPRINT_FILE).write_text(built + "\n", encoding="utf-8")
    assert build_exe.is_up_to_date(tmp_path, built)

    cache = app_file.parent / "__pycache__" / "app.cpython-311.pyc"
    cache.parent.mkdir()
    cache.write_bytes(b"compiled")
    app_file.write_bytes(b"x = 1\r\n")  # line endings only
    assert build_exe.is_up_to_date(tmp_path, build_exe.fingerprint(tmp_path))

    app_file.write_text("x = 2\n", encoding="utf-8")
    assert not build_exe.is_up_to_date(tmp_path, build_exe.fingerprint(tmp_path))
