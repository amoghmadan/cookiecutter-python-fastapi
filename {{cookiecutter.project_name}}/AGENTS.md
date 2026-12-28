# AGENTS.md — {{cookiecutter.project_name}}

Context for AI agents working in this generated project. This is an async **FastAPI + SQLModel + Typer CLI** service on Python 3.14+, managed with `uv` (no `requirements.txt`, no PostgreSQL required by default).

## Layout

```
.env / .env.example               # environment configuration (copy .env.example to .env)
pyproject.toml                    # dependencies, ruff, pytest, coverage, bandit, alembic config
src/{{cookiecutter.package_name}}/
  __main__.py                     # python -m {{cookiecutter.package_name}} <command>
  asgi.py                         # ASGI entrypoint: application
  settings.py                     # project settings (uppercase vars + env)
  conf/__init__.py                # builds Pydantic Settings from global_settings + FASTAPI_SETTINGS_MODULE
  conf/global_settings.py         # defaults
  core/
    asgi.py, handlers/asgi.py     # ASGIHandler builds the FastAPI app
    exceptions.py                 # custom Error exception
    management/                   # Typer CLI + commands/
  db/                             # engines, metadatas, sessions, reflect_database, models/base.py
  dependencies/database.py        # DBSes FastAPI dependency
  middleware/http/exception.py    # exception middleware
  migrations/                     # Alembic migrations
  models/__init__.py              # model registry used by dumpdata/loaddata
  schemas/                        # Pydantic/SQLModel schemas (domain/, entities/, base.py)
  urls/                           # urlpatterns, api/, v1/, health.py
  views/                          # route handlers (health.py)
  utils/                          # lifespan, timezone
{%- if cookiecutter.add_celery in [true, "true", "True", "yes", "1"] %}
  tasks/                          # Celery tasks
  celery.py                       # Celery app
{%- endif %}
test/                             # pytest suite (in-memory SQLite)
fixtures/                         # JSON fixtures next to src/ (created on demand)
```

## Commands (run from project root)

```bash
uv sync --dev                                       # install dependencies
cp .env.example .env                                # first-time setup
python -m {{cookiecutter.package_name}} runserver   # dev server (uvicorn)
python -m {{cookiecutter.package_name}} shell [--command "..."]
python -m {{cookiecutter.package_name}} dumpdata [model ...] [-o file.json] [-e label] [--pks ...]
python -m {{cookiecutter.package_name}} loaddata <fixture> [...] [--ignorenonexistent]
python -m {{cookiecutter.package_name}} startapp <name> [-V <version>]

uv run pytest                                       # -ra -q --cov=src --cov-fail-under=80
uv run ruff format . && uv run ruff check .
uv run ty check
uv run bandit -c pyproject.toml -r src

uv run alembic revision --autogenerate -m "Your message here"
uv run alembic upgrade head

TAG=latest docker compose up                        # or docker build -t {{cookiecutter.package_name}}:latest .
```

`[project.scripts]` is intentionally commented out in `pyproject.toml` — always invoke the CLI with `python -m {{cookiecutter.package_name}}`.

## Architecture & extension points

- **Settings:** `FASTAPI_SETTINGS_MODULE` (default `{{cookiecutter.package_name}}.settings`, set in `__main__.py`/`asgi.py`) selects the settings module. `conf/__init__.py` dynamically builds a Pydantic `Settings` model from uppercase attributes in `conf/global_settings.py`, overridden by uppercase attributes in that module, plus lowercase `celery_*` attributes. `settings.py` calls `load_dotenv()` and reads `SECRET_KEY`, `DEBUG`, `DATABASE_DEFAULT`, `CORS_ALLOW_ORIGINS`; `OPENAPI` schema/docs URLs (`/schema/`, `/schema/swagger/`, `/schema/redoc/`) are enabled only when `DEBUG=True`.
- **ASGI:** `asgi.py` → `core.asgi.get_asgi_application()` → `ASGIHandler` (`core/handlers/asgi.py`) builds `FastAPI(debug=settings.DEBUG, lifespan=lifespan, **settings.OPENAPI)`, registers `middleware`, `CORSMiddleware`, and all routers in `urls.urlpatterns`.
- **URLs:** `urls/__init__.py:urlpatterns` is the list of routers included by `ASGIHandler`. `urls/api/__init__.py` groups versioned routers under `/api`; `urls/api/v1/__init__.py` has `urlpatterns: list[APIRouter]` and `v1 = APIRouter(prefix="/v1")`; `urls/health.py` exposes `GET /health/` (`health_router`) returning `__version__` via `views.health.health` and `schemas.domain.health.HealthQuery`/`HealthResponse` (`throw=true` triggers `core.exceptions.Error`).
- **Database:** `db/__init__.py` exposes `engines`, `metadatas`, `sessions` keyed by alias (`DEFAULT_DB_ALIAS="default"`), plus `engine`, `metadata`, `session` for the default alias and `reflect_database`. Inject a session in endpoints via `dependencies.database.DBSes`. `db.models.base.Model` is the base SQLModel table class.
- **Models & fixtures:** define `SQLModel` table classes (subclassing `Model`) and export them from `models/__init__.py`; `dumpdata`/`loaddata` discover exported `SQLModel` subclasses with `__table__`. Fixture entries use Django's format `{"model": "{{cookiecutter.package_name}}.<model_lowercase>", "pk": ..., "fields": {...}}` and live in `fixtures/` next to `src/`; plain JSON plus `.gz`, `.bz2`, `.xz`, `.lzma`, `.zip` are supported.
- **CLI:** Typer commands in `core/management/commands/` are registered by adding their `cli` (`Typer`) instance to `commands` in `core/management/commands/__init__.py`. `startapp <name> [-V <version>]` scaffolds `apps/<name>/` with `management/` group, `commands` list, and `v<N>/urls/` router stubs; wiring the router into `urls/api/v<N>/__init__.py` and CLI group into `core/management/commands/__init__.py` is a manual step printed by the command.
- **Migrations:** Alembic config lives in `pyproject.toml` (`script_location = "{{cookiecutter.package_name}}:migrations"`); revision files go in `src/{{cookiecutter.package_name}}/migrations/versions/`.
- **Versioning:** `setuptools_scm` derives `__version__` from git tags and writes `src/{{cookiecutter.package_name}}/__version__.py` (excluded from ruff and coverage). Keep git history intact; the Dockerfile installs `git` for this reason.
{%- if cookiecutter.add_celery in [true, "true", "True", "yes", "1"] %}
- **Celery:** enabled for this project. `{{cookiecutter.package_name}}/celery.py` defines `app = Celery("{{cookiecutter.package_name}}")`, loads `celery_*` settings with namespace `celery`, and autodiscovers `{{cookiecutter.package_name}}.tasks`. `settings.py` sets lowercase `celery_*` variables; `.env.example` provides `CELERY_BROKER_URL`. `{{cookiecutter.package_name}}/__init__.py` exports `celery_app`. Add task modules under `tasks/`.
{%- endif %}

## Adding a feature — quick checklist

1. **Endpoint:** schema in `schemas/domain/`, handler in `views/`, `APIRouter` in `urls/api/v1/` registered in `urls/api/v1/__init__.py:urlpatterns`, tests under `test/`.
2. **Model:** class in `models/` exported from `models/__init__.py`, Alembic autogenerated migration, tests covering serialization/fixtures if relevant.
3. **CLI command:** new module under `core/management/commands/`, add its `Typer` instance to `commands`, test via `cli_client` (`CliRunner`).
4. **Settings:** uppercase defaults in `conf/global_settings.py`, overrides in `settings.py`, env keys in `.env.example` and `.env`.
5. Keep coverage ≥80% (`pyproject.toml` `--cov-fail-under=80`) and run `uv run ruff format .`, `uv run ruff check .`, `uv run ty check`, `uv run pytest` before committing.

## Testing conventions

- `test/conftest.py` sets `FASTAPI_SETTINGS_MODULE=test.settings` (in-memory SQLite) and provides `client` (`TestClient` with lifespan) and `cli_client` (Typer `CliRunner`).
- `test/settings.py` overrides `DATABASES` to `sqlite+aiosqlite:///:memory:`; `test/fake_settings.py` exercises `settings_from_module`.
- Mirror the `src/` package structure under `test/` (`test/views/`, `test/urls/`, `test/core/management/commands/`, etc.).
- `dumpdata`/`loaddata` tests monkeypatch `sessions` and `settings` on the command modules and attach fixture models to `{{cookiecutter.package_name}}.models`.

## Commit convention

Atomic commits using `<type>(<optional scope>): <emoji> <imperative message>`:

`feat ✨`, `fix 🐛`, `docs 📝`, `style 💄`, `refactor ♻️`, `perf ⚡`, `test ✅`, `build 📦`, `ci 👷`, `chore 🔧`, `revert ⏪`, breaking `feat! 💥`.

Example: `feat(health): ✨ replace ping endpoint with health check`
