# jobapp — local-first job application tracker & cover letters

Apply for jobs faster without giving up control of your data or your honesty.

- **Experience profile, entered once.** Jobs, projects, skills, education and languages, with every
  achievement stored as a separate, tagged record. Edit it in the UI, or import/export YAML.
- **References at hand.** Keep the people who can vouch for you (name, work title, company, email,
  phone) on the Profile page and copy any field — or the whole block — into application forms with
  one click.
- **Paste a job posting** and get the title, company, location, requirements, nice-to-haves, tech
  stack and application instructions extracted (including "no cover letter, CV only"). Correct
  anything before saving.
- **Grounded cover letters.** The generator picks your most relevant achievements and may only use
  facts from your profile. A **gap report** lists each requirement as *met*, *partly met* or *not
  covered*, and gaps are written honestly (or left as a clearly marked `[[placeholder]]`).
- **Pluggable language models:** Anthropic Claude or Google Gemini (cloud), Ollama (fully local),
  or a **template mode** that uses no AI at all.
- **Every version is saved** (generated and edited) and linked to its application. Export to
  **DOCX, PDF, Markdown or plain text**.
- **Application tracking** with exactly five statuses (*In progress, Applied, Interview,
  Closed - Hired, Closed - Rejected*), a full status history, search/filter/sort, a dashboard
  (counts, applications per week, response rate, rejections), follow-up reminders and CSV export.

> Screenshots: coming soon.

---

## Privacy first — read this

- **Everything is stored locally** in a SQLite database in your user data folder, *outside* this
  repository. Nothing is synced or uploaded.
- **Template mode and Ollama never send anything off your machine.**
- ⚠️ **Cloud providers (Anthropic, Gemini) receive data.** When you extract a posting or generate a
  letter with a cloud provider, the **job posting text and the selected facts from your profile**
  are sent to that provider and handled under *their* terms and data-retention policies. Your
  contact details (name, email, phone, links) and your references are **never** sent; contact
  details are added to the letter locally.
- The active provider is always shown in the sidebar (**green "Local"** or **amber "Cloud"**).
  Choosing a cloud provider requires a one-time consent, and the app asks again before every
  request.
- API keys are read from environment variables or a local `.env` file only. They are never
  stored in the database.

| OS | Default data folder |
|---|---|
| Windows | `%LOCALAPPDATA%\jobapp\` |
| macOS | `~/Library/Application Support/jobapp/` |
| Linux | `~/.local/share/jobapp/` |

Override it with `JOBAPP_DATA_DIR` or `--data-dir`. The folder contains `jobapp.db`, `exports/`,
`backups/` and `logs/`.

---

## Install

Requires **Python 3.11+**. Node.js is only required to change or rebuild the React frontend.

```bash
git clone https://github.com/<you>/job-application-manager.git
cd job-application-manager

# recommended: uv (https://docs.astral.sh/uv/)
uv sync
# or plain pip
python -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e .
```

### Try the demo (fictional data)

```bash
jobapp seed-demo          # separate demo database with a fictional profile and 12 applications
jobapp run --demo         # opens http://127.0.0.1:8080
```

### Use it for real

```bash
cp examples/example_profile.yaml ~/my_profile.yaml   # keep your real file OUTSIDE the repo
# edit ~/my_profile.yaml, then:
jobapp import-profile ~/my_profile.yaml
jobapp run                # or simply: jobapp
```

You can also start with an empty profile and fill it in on the **Profile** page.

### Standalone executable (no Python needed)

Build a single `jobapp.exe` that you can double-click or copy to any Windows machine:

```bash
uv sync --extra build
npm ci --prefix frontend
npm run build --prefix frontend
uv run pyinstaller packaging/jobapp.spec --noconfirm --clean
# -> dist/jobapp.exe   (about 60 MB; starts in a few seconds)
```

**Automatic rebuilds:** after `uv run pre-commit install`, git hooks keep `dist/jobapp.exe` in
sync with the code. After every commit, merge/pull, checkout and rebase,
`packaging/build_exe.py` checks whether anything that goes into the exe changed (app code,
packaging, examples, dependencies). If something did, it rebuilds and smoke-tests the exe;
otherwise it does nothing. Run `python packaging/build_exe.py` by hand at any time (add
`--force` to always rebuild). Set `JOBAPP_SKIP_EXE_BUILD=1` to skip one automatic rebuild.
Close a running `jobapp.exe` first, because Windows can't replace a running program.

- **Double-click `jobapp.exe`.** The app opens in your browser. A console window shows the
  address (the first free port from 8080). Keep that window open while you work; closing it
  quits the app.
- Your data goes to the same data folder as before (see the table above), not next to the exe,
  so you can replace or move the exe freely.
- For cloud providers, put a `.env` file **next to `jobapp.exe`** (same format as
  `.env.example`).
- Every CLI command also works from the exe, for example
  `jobapp.exe seed-demo`, `jobapp.exe run --demo` or `jobapp.exe import-profile my_profile.yaml`.
- To build a folder instead (`dist/jobapp/jobapp.exe`, slightly faster start), run
  `uv run pyinstaller packaging/jobapp.spec --noconfirm -- --onedir`.
- The exe is not code-signed, so Windows SmartScreen may warn the first time
  (*More info → Run anyway*). Build it yourself from source if you prefer.
- PyInstaller builds for the OS it runs on; the same command makes a macOS or Linux binary
  there. CI builds the Windows exe and uploads it as an artifact.

---

## Configuration

Copy `.env.example` to `.env` (git-ignored) and fill in only what you use:

| Variable | Purpose |
|---|---|
| `ANTHROPIC_API_KEY` | Enables Anthropic Claude (cloud) |
| `GEMINI_API_KEY` | Enables Google Gemini (cloud) |
| `OLLAMA_HOST` | Ollama server, default `http://localhost:11434` |
| `JOBAPP_DATA_DIR` | Data folder override |
| `JOBAPP_ANTHROPIC_MODEL` / `JOBAPP_GEMINI_MODEL` / `JOBAPP_OLLAMA_MODEL` | Default model names (also editable in Settings) |
| `JOBAPP_OLLAMA_NUM_CTX` | Context window for local models (default 8192) |
| `JOBAPP_LLM_TIMEOUT_SECONDS` | Request timeout (default 120) |

Choose the provider and follow-up reminder period (default 14 days) on the **Settings** page.

### Local models with Ollama

1. Install [Ollama](https://ollama.com) and start it (`ollama serve`).
2. Pull a model, for example `ollama pull llama3.1:8b`.
3. Select **Ollama (local model)** in Settings and click **Check availability**.

Small local models write weaker letters than large cloud models, but the grounding checks below
apply to every provider. The template mode works with no model at all.

---

## How "no invented facts" is enforced

1. **Deterministic selection (no AI).** Requirements are matched against your profile using tags,
   technology names (with aliases such as *k8s → Kubernetes*), keywords and recency.
2. **Fact pack.** Only the selected facts are sent to the model, each with an ID (`E1` job,
   `A3` achievement, `S2` skill, ...). Contact details are excluded.
3. **Structured output with citations.** The model returns JSON: every sentence is labelled
   *claim*, *generic*, *gap* or *placeholder*, and claims must cite fact IDs.
4. **Gap-report guards.** A requirement can't be marked *met* without valid evidence, and a
   technology that isn't in your profile is always *not covered*, whatever the model says.
5. **Deterministic validator.** It checks citations, numbers (40% stays 40%; "45%" is flagged),
   years of experience, technologies claimed but not in your profile, and unknown employer or
   other names. If the draft fails, the model gets **one retry** with the list of problems. If it
   still fails, the letter is saved as *failed* and you must review and confirm it before it can
   be marked final.
6. **Your edits are re-checked** against your whole profile whenever you save a new version.
7. The posting is treated as **untrusted input** (prompt-injection text inside a posting is
   ignored and can't become a "fact").

The validator is heuristic. A vague paraphrase such as "extensive cloud experience" can slip
through, so the UI shows the cited facts for each requirement. **You are always the final
reviewer.**

---

## CLI

```text
jobapp                     start the UI (same as `jobapp run`)
jobapp run [--demo] [--port N] [--native]   (default port: first free one from 8080)
jobapp init                create the data folder and database
jobapp import-profile FILE replace your profile from YAML (line-numbered errors)
jobapp export-profile FILE write your profile to YAML
jobapp export-csv [FILE]   export all applications (UTF-8, opens in Excel)
jobapp backup              copy the database to backups/
jobapp migrate             apply database migrations (a backup is made first)
jobapp seed-demo [--force] create the fictional demo database
```

The UI binds to `127.0.0.1` only.

---

## Data model (SQLite, SQLAlchemy 2.0, Alembic)

- **Profile:** `profile`, `letter_preferences`, `work_experience`, `project`, `achievement`
  (+ `tag`, `achievement_tag`), `skill` (+ `skill_alias`), `education`, `language_skill`,
  `reference`
- **Postings:** `job_posting`, `posting_requirement` (required / nice to have)
- **Tracking:** `application` (status limited to the five values by a CHECK constraint),
  `status_history` (every change, with timestamp and note)
- **Letters:** `letter_version` (origin, provider/model, cloud flag, prompt version, cited facts,
  validation result, final flag) and `gap_report_item`
- **Settings:** `app_setting`

Migrations run automatically on start, after a timestamped backup.

---

## Development

```bash
uv sync --extra dev
uv run pre-commit install     # ruff, gitleaks and a guard against committing *.db/*.docx/*.pdf
uv run pytest                 # unit, integration, grounding and API tests (no network)
cd frontend
npm ci
npm run lint && npm test && npm run build
cd ..
uv run ruff check . && uv run ruff format --check . && uv run mypy src
```

CI (GitHub Actions) runs lint, type checks and tests on Ubuntu and Windows with Python
3.11–3.13. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Not in v1

Fetching postings from URLs, CV tailoring, letters in languages other than English, more providers
(OpenAI, Mistral, OpenAI-compatible endpoints), semantic/embedding matching, keyring storage for
keys, database encryption, email/calendar integration, multiple profiles, and a packaged installer.

## License

[MIT](LICENSE). The bundled DejaVu Sans font is under its own free license
(`src/jobapp/export/fonts/LICENSE-DejaVu.txt`). The bundled Plus Jakarta Sans UI font is under the
SIL Open Font License (`frontend/public/fonts/OFL-PlusJakartaSans.txt`).
