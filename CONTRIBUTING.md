# Contributing

Thanks for helping! This project handles personal career data, so privacy rules come first.

## Golden rules

1. **Never commit personal data.** No real profiles, databases (`*.db`), generated letters
   (`*.docx`, `*.pdf`), exports or `.env` files. Use the fictional `examples/` data in tests and
   issues. The pre-commit hooks (gitleaks plus a file-type guard) help, but they are not a
   guarantee.
2. **Never weaken the grounding rule.** Changes to prompts, selection or the validator must keep
   `tests/grounding/` green, and new behaviour needs a test that would catch an invented fact.
3. **Tests never use the network.** Use `jobapp.llm.fake_provider.FakeProvider`. Real-provider
   evaluations go under `tests/llm_eval/`, marked `@pytest.mark.llm` (excluded by default).

## Setup

```bash
uv sync --extra dev
cd frontend && npm ci && cd ..
uv run pre-commit install
uv run pytest
```

Without uv: `python -m venv .venv`, activate it, then `pip install -e ".[dev]"`.

## Checks (same as CI)

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run pytest --cov
cd frontend && npm run lint && npm test && npm run build && cd ..
```

## Project layout

| Path | What lives there |
|---|---|
| `src/jobapp/domain/` | Pure code: statuses, Pydantic schemas, text/tech vocabulary |
| `src/jobapp/db/` | SQLAlchemy models, engine, Alembic migrations |
| `src/jobapp/services/` | Use cases called by the UI and CLI (one transaction each) |
| `src/jobapp/posting/` | Posting normalisation, heuristic parser, LLM extraction |
| `src/jobapp/llm/` | `LLMProvider` protocol and adapters |
| `src/jobapp/generation/` | Fact pack, selection, prompts, pipeline, validator, template mode |
| `src/jobapp/export/` | DOCX / PDF / Markdown / text |
| `src/jobapp/api/` | FastAPI routes, DTOs and local SPA host |
| `frontend/` | React + TypeScript pages, shared components and tests |
| `src/jobapp/frontend_dist/` | Production React build bundled into wheels and executables |
| `packaging/` | PyInstaller spec, launcher, icon and `build_exe.py` (auto-rebuild of the executable) |

## Building the executable

Use Node.js 22+, run `npm ci --prefix frontend`, `npm run build --prefix frontend`, then
`uv sync --extra build` and `uv run pyinstaller packaging/jobapp.spec --noconfirm --clean`.
The git hooks from `uv run pre-commit install` do this for you: `packaging/build_exe.py` runs
after every commit, merge/pull, checkout and rebase. It rebuilds `dist/jobapp.exe` only when
something in `src/jobapp`, `frontend`, `packaging`, `examples`, `pyproject.toml` or `uv.lock` changed. If you
add another location that affects the build, add it to `INPUTS` in that script.
If you add runtime files that are read from disk (templates, migrations, fonts, data) or
modules that are only imported lazily, add them to `datas` / `hiddenimports` in
`packaging/jobapp.spec`, then smoke-test `dist/jobapp.exe seed-demo` and `dist/jobapp.exe run`.

## Database changes

1. Edit `src/jobapp/db/models.py`.
2. Generate a migration against a scratch data dir:
   `JOBAPP_DATA_DIR=/tmp/jobapp-dev uv run alembic revision --autogenerate -m "describe change"`
3. Review the generated file (SQLite uses batch mode), then run the tests.
   `test_migrations_match_models_and_downgrade` fails if models and migrations drift apart.

## Adding a model provider

Implement `generate_json()` and `check_available()` from `jobapp.llm.base.LLMProvider`, map SDK
errors to `LLMUnavailableError` / `LLMError` / `LLMResponseError`, register it in
`jobapp/llm/registry.py` and `services/settings_service.py`, and mark it correctly as local or
cloud (this drives the privacy badge and consent dialogs).

## Commits and pull requests

- Small, focused PRs with a clear description; [Conventional Commits](https://www.conventionalcommits.org)
  style is welcome (`feat:`, `fix:`, `docs:` …).
- Update the README when behaviour or configuration changes.
- Screenshots in PRs must use the demo data only.
