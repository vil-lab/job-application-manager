"""Command line interface: `jobapp --help`."""

from __future__ import annotations

import logging
from datetime import date
from pathlib import Path
from typing import Annotated

import typer

from jobapp.app_context import AppContext, bootstrap

app = typer.Typer(
    help="Local-first job application tracker and cover letter generator.",
    no_args_is_help=False,
)

DataDirOpt = Annotated[
    Path | None,
    typer.Option("--data-dir", help="Override the data directory (default: OS user data dir)."),
]
DemoOpt = Annotated[bool, typer.Option("--demo", help="Use the separate demo database.")]


@app.callback(invoke_without_command=True)
def _default(ctx: typer.Context) -> None:
    """Without a command, start the UI on the real data directory."""
    if ctx.invoked_subcommand is None:
        run()


def _ctx(data_dir: Path | None, demo: bool = False) -> AppContext:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    return bootstrap(data_dir, demo=demo)


@app.command()
def init(data_dir: DataDirOpt = None) -> None:
    """Create the data directory and database (runs migrations)."""
    ctx = _ctx(data_dir)
    typer.echo(f"Data directory: {ctx.paths.root}")
    typer.echo(f"Database:       {ctx.paths.db_file}")


@app.command()
def migrate(data_dir: DataDirOpt = None, demo: DemoOpt = False) -> None:
    """Upgrade the database schema (a backup is made first)."""
    ctx = _ctx(data_dir, demo)
    typer.echo(f"Database is at revision {ctx.db.current_revision()}")


@app.command("import-profile")
def import_profile(path: Path, data_dir: DataDirOpt = None, demo: DemoOpt = False) -> None:
    """Import (replace) your experience profile from a YAML file."""
    from jobapp.services.profile_service import ProfileImportError, import_profile_yaml

    ctx = _ctx(data_dir, demo)
    try:
        with ctx.db.session() as s:
            profile = import_profile_yaml(s, path.read_text(encoding="utf-8"))
            typer.echo(
                f"Imported profile for {profile.full_name}: {len(profile.experiences)} jobs, "
                f"{len(profile.achievements)} achievements, {len(profile.skills)} skills."
            )
    except ProfileImportError as exc:
        for err in exc.errors:
            typer.echo(f"  {err}", err=True)
        raise typer.Exit(1) from exc


@app.command("export-profile")
def export_profile(path: Path, data_dir: DataDirOpt = None, demo: DemoOpt = False) -> None:
    """Export your profile to YAML."""
    from jobapp.services.profile_service import export_profile_yaml

    ctx = _ctx(data_dir, demo)
    with ctx.db.session() as s:
        path.write_text(export_profile_yaml(s), encoding="utf-8")
    typer.echo(f"Wrote {path}")


@app.command("export-csv")
def export_csv(
    path: Annotated[Path | None, typer.Argument()] = None,
    data_dir: DataDirOpt = None,
    demo: DemoOpt = False,
) -> None:
    """Export all applications to CSV."""
    from jobapp.services.application_service import list_applications
    from jobapp.services.csv_export import write_applications_csv

    ctx = _ctx(data_dir, demo)
    target = path or ctx.paths.exports / f"applications_{date.today().isoformat()}.csv"
    with ctx.db.session() as s:
        write_applications_csv(list_applications(s), target)
    typer.echo(f"Wrote {target}")


@app.command()
def backup(data_dir: DataDirOpt = None, demo: DemoOpt = False) -> None:
    """Make a copy of the database in the backups folder."""
    ctx = _ctx(data_dir, demo)
    path = ctx.db.backup(ctx.paths.backups)
    typer.echo(f"Backup written to {path}" if path else "Nothing to back up yet.")


@app.command("seed-demo")
def seed_demo(
    data_dir: DataDirOpt = None,
    force: Annotated[bool, typer.Option(help="Wipe and re-create the demo database.")] = False,
) -> None:
    """Create the fictional demo database (separate from your real data)."""
    from jobapp.services.demo_seed import seed_demo as _seed

    ctx = _ctx(data_dir, demo=True)
    if force:
        ctx.db.dispose()
        for suffix in ("", "-wal", "-shm"):
            Path(f"{ctx.paths.db_file}{suffix}").unlink(missing_ok=True)
        ctx = _ctx(data_dir, demo=True)
    try:
        with ctx.db.session() as s:
            n = _seed(s)
    except RuntimeError as exc:
        typer.echo(f"{exc}", err=True)
        raise typer.Exit(1) from exc
    typer.echo(f"Demo database with {n} fictional applications: {ctx.paths.db_file}")
    typer.echo("Start it with: jobapp run --demo")


@app.command()
def run(
    data_dir: DataDirOpt = None,
    demo: DemoOpt = False,
    port: Annotated[
        int | None,
        typer.Option(help="Port for the local web UI (default: first free port from 8080)."),
    ] = None,
    native: Annotated[
        bool, typer.Option(help="Legacy native-window flag; opens the browser with React.")
    ] = False,
    show: Annotated[bool, typer.Option(help="Open the browser automatically.")] = True,
) -> None:
    """Start the local UI (binds to 127.0.0.1 only)."""
    from jobapp.api.app import find_free_port, run_ui

    ctx = _ctx(data_dir, demo)
    run_ui(ctx, port=port or find_free_port(), native=native, show=show)


def main() -> None:
    app()


if __name__ == "__main__":
    main()
