# AGENTS.md — Context for AI Agents

This repository is a **Cookiecutter template** for an async FastAPI + SQLModel + Typer CLI service, not an installed Python package. The directory `{{cookiecutter.project_name}}/` is rendered with Jinja; files under it are **not valid Python/TOML until rendered**, so do not try to run `pytest`, `ruff`, or `uv` from this repository root.

## Repository layout

```
cookiecutter.json                 # prompt defaults/context variables
hooks/
  pre_prompt.py                   # checks required tools on PATH (git, uv)
  pre_gen_project.py              # validates rendered context
  post_gen_project.py             # optional Celery scaffolding, git init/commit, uv sync, .env copy
{{cookiecutter.project_name}}/    # the project template (rendered output)
  pyproject.toml                  # uv/PEP 621 metadata, ruff, pytest, coverage, bandit, alembic config
  src/{{cookiecutter.package_name}}/
  test/
```

## Context variables (`cookiecutter.json`)

| Key | Default | Notes |
| --- | --- | --- |
| `project_name` | `app` | Display name / project directory (used in `OPENAPI["title"]`) |
| `package_name` | `app` | Lowercase Python identifier for the import package; must not be a keyword or stdlib module |
| `project_description` | `Example application` | Non-empty |
| `author_name`, `author_email` | `Your Name`, `your@email.com` | Email validated by regex |
| `add_celery` | `false` | Boolean flag (JSON boolean or truthy string like `"true"`, `"yes"`, `"1"`) |

**Critical rule for tests and templates:** never hardcode the default package name `app` in expected strings. Use `{{cookiecutter.package_name}}` inside string literals (e.g. `"{{cookiecutter.package_name}}.widget"`, `"{{cookiecutter.package_name}}/urls/api/v1/__init__.py"`) so generated projects work with any chosen package name.

## Hooks

- `hooks/pre_prompt.py` — aborts if `git` or `uv` is missing.
- `hooks/pre_gen_project.py` — validates non-empty fields, lowercase identifier `package_name` (not a keyword or stdlib module), email format, and `add_celery` boolean.
- `hooks/post_gen_project.py` — when `add_celery` renders as `"True"`, writes `<package>/celery.py` and `<package>/tasks/__init__.py`; then runs `git init -b main`, `git add .`, `git commit -m "Initial commit"`, `uv sync`, and copies `.env.example` to `.env`.

Note: template files test `cookiecutter.add_celery in [true, "true", "True", "yes", "1"]`; `post_gen_project.py` checks `"{{ cookiecutter.add_celery }}" == "True"`. Keep both in sync when changing this option.

## Developing and testing the template

Render into a temporary directory (hooks run `git commit` and `uv sync`, so do not render into the workspace):

```bash
TMP=/private/var/folders/7v/f9qkw_hs5ql7w5ymctlhcqsr0000gn/T/opencode
uvx cookiecutter /path/to/cookiecutter-python-fastapi --no-input -o "$TMP/render"
cd "$TMP/render/app"
uv run pytest -q --no-cov
```

Always smoke-test **both** `add_celery=false` (default) and `add_celery=true`, and ideally a non-default `package_name` (e.g. `package_name=assess project_name=assess`), to catch hardcoded names and Jinja whitespace/conditional bugs.

Quality checks inside a rendered project:

```bash
uv run pytest                         # addopts: -ra -q --cov=src --cov-fail-under=80
uv run ruff format . && uv run ruff check .
uv run ty check
uv run bandit -c pyproject.toml -r src
```

## Generated project architecture (`src/<package>/`)

- `__main__.py` — sets `FASTAPI_SETTINGS_MODULE` to `<package>.settings` and invokes `core.management.execute_from_command_line`; the CLI is run as `python -m <package> <command>`. `[project.scripts]` is intentionally commented out in `pyproject.toml`.
- `asgi.py`, `core/asgi.py`, `core/handlers/asgi.py` — `ASGIHandler` constructs the `FastAPI` app, registers `middleware`, `CORSMiddleware`, and all routers from `urls.urlpatterns`.
- `conf/__init__.py` — dynamically builds a Pydantic `Settings` model from uppercase attributes in `conf/global_settings.py` overridden by the module named in `FASTAPI_SETTINGS_MODULE` (also picks up lowercase `celery_*` attributes). Raises `ValueError` if `FASTAPI_SETTINGS_MODULE` is unset.
- `settings.py` — loads `.env` via `python-dotenv`; defines `BASE_DIR`, `DEBUG`, `SECRET_KEY`, `DATABASES`, `TIME_ZONE`, `OPENAPI`, `LOGGING`, CORS, and optional `celery_*` settings. `OPENAPI` schema/docs URLs are enabled only when `DEBUG=True`.
- `db/` — SQLModel `AsyncEngine`/`AsyncSession` registries (`engines`, `metadatas`, `sessions`) keyed by alias (`DEFAULT_DB_ALIAS="default"`), plus `reflect_database`. Re-exports `engine`, `metadata`, `session` for the default alias.
- `models/` — `db/models/base.py` defines the base `Model`; `models/__init__.py` is the model registry inspected by `dumpdata`/`loaddata` for `SQLModel` subclasses with `__table__`.
- `urls/` — `urlpatterns: list[APIRouter]` included by `ASGIHandler`. `urls/api/__init__.py` prefixes `/api`; `urls/api/v1/__init__.py` prefixes `/v1` and has an empty `urlpatterns` placeholder; `urls/health.py` defines `health_router` (`prefix="/health"`, `GET /health/`).
- `views/health.py` & `schemas/domain/health.py` — `HealthQuery(throw: bool = False)`, `HealthResponse(reply: str)`, and async `health` view executing `SELECT CAST(:version AS TEXT) AS version;` to return `__version__`. `throw=True` raises `core.exceptions.Error`.
- `core/exceptions.py`, `middleware/http/exception.py` — custom `Error` and ASGI exception handling (returns `500 {"detail": "Internal Server Error"}`).
- `core/management/commands/` — Typer CLI commands: `dumpdata`, `loaddata`, `runserver`, `shell`, `startapp`. Register new commands by adding their `Typer` instance to `commands` in `core/management/commands/__init__.py`.
  - `dumpdata` / `loaddata` use Django-style JSON fixtures (`{"model": "<package>.<model_lowercase>", "pk": ..., "fields": {...}}`) in `fixtures/` next to `src/`; plain JSON plus `.gz`, `.bz2`, `.xz`, `.lzma`, `.zip`.
  - `startapp <name> [-V <version>]` scaffolds `apps/<name>/` with `management/` group stub, `commands` list stub, and versioned `v<N>/urls/` router stub; wiring routers and CLI sub-groups into the project is a documented manual step.
- `migrations/` — Alembic (`script_location = "<package>:migrations"` in `pyproject.toml`).
- `utils/lifespan.py` — application lifespan setup.

## Testing conventions inside the generated project

- `test/conftest.py` sets `FASTAPI_SETTINGS_MODULE=test.settings` (in-memory SQLite) and provides `client` (`TestClient` with lifespan) and `cli_client` (Typer `CliRunner`).
- `test/settings.py` overrides `DATABASES` to `sqlite+aiosqlite:///:memory:`; `test/fake_settings.py` exercises `settings_from_module` including lowercase `celery_*` settings.
- `pyproject.toml` enforces `--cov=src --cov-fail-under=80`; keep new source covered.
- Tests leveraging `dumpdata`/`loaddata` monkeypatch `sessions` and `settings` on the command modules and attach `Widget`/`Composite` fixtures to `<package>.models`.
- Prefer full-tree imports from `{{cookiecutter.package_name}}` and explicit assertions on rendered output.

## Jinja & packaging gotchas

- Use `{%- ... %}` / `{%- ... -%}` in template conditionals to avoid stray blank lines in generated Python/TOML.
- `setuptools_scm` derives `__version__` from git tags and writes `src/<package>/__version__.py` (excluded from ruff and coverage). That is why `post_gen_project.py` initializes git and why the Dockerfile installs git.
- Requires Python >= 3.14 and `uv`; default DB is `sqlite+aiosqlite:///db.sqlite3`. No PostgreSQL service or `requirements.txt` is used.
- Docker: `Dockerfile` (multi-stage, `uvicorn <package>.asgi:application`, `HEALTHCHECK` on `GET /health/`) and `docker-compose.yaml` (`TAG` image tag, port 8000).
- Known quirks in current template (worth fixing if touching those areas): `settings.py` has `celrery_default_queue` (typo for `celery_default_queue`), and the `Framework :: FastAPI :: 0.168.5` classifier lags the `fastapi>=0.170.0` dependency.

## Commit convention

Atomic commits using `<type>(<optional scope>): <emoji> <imperative message>`:

`feat ✨`, `fix 🐛`, `docs 📝`, `style 💄`, `refactor ♻️`, `perf ⚡`, `test ✅`, `build 📦`, `ci 👷`, `chore 🔧`, `revert ⏪`, breaking `feat! 💥`.

Example: `feat(celery): ✨ add optional Celery support`
