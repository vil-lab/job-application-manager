"""Filesystem locations. All user data lives outside the repository."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from platformdirs import user_data_dir

APP_NAME = "jobapp"


def default_data_dir() -> Path:
    return Path(user_data_dir(APP_NAME, appauthor=False, roaming=False))


@dataclass(frozen=True)
class DataPaths:
    root: Path

    @property
    def db_file(self) -> Path:
        return self.root / "jobapp.db"

    @property
    def exports(self) -> Path:
        return self.root / "exports"

    @property
    def backups(self) -> Path:
        return self.root / "backups"

    @property
    def logs(self) -> Path:
        return self.root / "logs"

    def ensure(self) -> DataPaths:
        for path in (self.root, self.exports, self.backups, self.logs):
            path.mkdir(parents=True, exist_ok=True)
        return self


def resolve_data_paths(data_dir: Path | None = None, *, demo: bool = False) -> DataPaths:
    root = Path(data_dir).expanduser() if data_dir else default_data_dir()
    if demo:
        root = root / "demo"
    return DataPaths(root=root.resolve())


def package_root() -> Path:
    return Path(__file__).resolve().parent


def examples_dir() -> Path:
    """Fictional example data: bundled in the wheel, or the repo's examples/ in dev installs."""
    bundled = package_root() / "_examples"
    if bundled.is_dir():
        return bundled
    return package_root().parents[1] / "examples"
