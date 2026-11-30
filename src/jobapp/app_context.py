"""Application bootstrap shared by the CLI and the UI."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from jobapp.config import Settings, get_settings
from jobapp.db.engine import Database
from jobapp.paths import DataPaths, resolve_data_paths

log = logging.getLogger(__name__)


@dataclass
class AppContext:
    settings: Settings
    paths: DataPaths
    db: Database
    demo: bool = False


def bootstrap(
    data_dir: Path | None = None, *, demo: bool = False, settings: Settings | None = None
) -> AppContext:
    settings = settings or get_settings()
    paths = resolve_data_paths(data_dir or settings.data_dir, demo=demo).ensure()
    db = Database.for_file(paths.db_file)
    backup = db.migrate(backup_dir=paths.backups)
    if backup:
        log.info("Backed up database before migrating: %s", backup)
    return AppContext(settings=settings, paths=paths, db=db, demo=demo)
