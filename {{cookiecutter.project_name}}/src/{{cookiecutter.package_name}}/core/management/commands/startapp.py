import keyword
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

import typer

from {{cookiecutter.package_name}}.conf import settings

PACKAGE_NAME = "{{cookiecutter.package_name}}"

RESERVED_NAMES: frozenset[str] = frozenset(
    {
        "api",
        "apps",
        "asgi",
        "conf",
        "core",
        "db",
        "dependencies",
        "middleware",
        "migrations",
        "models",
        "schemas",
        "services",
        "settings",
        "tasks",
        "urls",
        "utils",
        "views",
    }
)

APP_NAME_PATTERN = re.compile(r"[a-z][a-z0-9_]*")

MANAGEMENT_STUB = """from typer import Typer

from {package}.apps.{name}.management.commands import commands

group: Typer = Typer(name="{name}", help="{name} app management commands.")

__all__ = ["group"]
"""


COMMANDS_STUB = """from typer import Typer

commands: list[Typer] = []

__all__ = ["commands"]
"""

URLS_STUB = """from fastapi import APIRouter

{name}_router: APIRouter = APIRouter(prefix="/{name}", tags=["{name}"])

__all__ = ["{name}_router"]
"""


class StartappError(Exception):
    """Raised when an app cannot be scaffolded."""


@dataclass(frozen=True)
class ScaffoldResult:
    """Paths created by :func:`create_app`."""

    app_dir: Path
    version_dir: Path
    created_shared: bool


cli = typer.Typer()


def package_root() -> Path:
    """Return the project package directory that owns ``apps/``."""
    if not isinstance(__package__, str):
        raise StartappError("Cannot determine the project package name.")
    return settings.BASE_DIR / __package__.split(".")[0]  # type: ignore[attr-defined]


def validate_app_name(name: str) -> None:
    """Validate an app name as a lowercase, non-reserved Python identifier."""
    if not APP_NAME_PATTERN.fullmatch(name):
        raise StartappError(
            f"Invalid app name '{name}'. Use a lowercase Python identifier "
            "(letters, digits, underscores; cannot start with a digit or underscore)."
        )
    if keyword.iskeyword(name):
        raise StartappError(f"Invalid app name '{name}'. It is a Python keyword.")
    if name in RESERVED_NAMES:
        raise StartappError(
            f"Invalid app name '{name}'. It is reserved by the project."
        )


def _shared_files(name: str) -> dict[Path, str]:
    app = Path("apps") / name
    return {
        app / "__init__.py": "",
        app / "management" / "__init__.py": MANAGEMENT_STUB.format(
            package=PACKAGE_NAME,
            name=name,
        ),
        app / "management" / "commands" / "__init__.py": COMMANDS_STUB.format(
            name=name,
        ),
        app / "services" / "__init__.py": "",
        app / "entities" / "__init__.py": "",
        app / "utils" / "__init__.py": "",
    }


def _version_files(name: str, api_version: int) -> dict[Path, str]:
    version_dir = Path("apps") / name / f"v{api_version}"
    return {
        version_dir / "__init__.py": "",
        version_dir / "schemas" / "__init__.py": "",
        version_dir / "schemas" / "domain" / "__init__.py": "",
        version_dir / "views" / "__init__.py": "",
        version_dir / "urls" / "__init__.py": URLS_STUB.format(name=name),
    }


def create_app(root: Path, name: str, api_version: int) -> ScaffoldResult:
    """Scaffold ``apps/<name>/`` and its ``v<N>`` slice under ``root``."""
    validate_app_name(name)
    if api_version < 1:
        raise StartappError("API version must be a positive integer.")

    apps_dir = root / "apps"
    app_dir = apps_dir / name
    version_dir = app_dir / f"v{api_version}"

    if apps_dir.exists() and not apps_dir.is_dir():
        raise StartappError(f"'{apps_dir}' exists but is not a directory.")
    if version_dir.exists():
        raise StartappError(f"'{version_dir}' already exists; nothing to scaffold.")
    if app_dir.exists() and not (app_dir / "__init__.py").is_file():
        raise StartappError(f"'{app_dir}' exists but is not a startapp package.")

    created_shared = not app_dir.exists()
    files: dict[Path, str] = {}
    if created_shared:
        files.update(_shared_files(name))
    files.update(_version_files(name, api_version))

    apps_dir.mkdir(parents=True, exist_ok=True)
    apps_init = apps_dir / "__init__.py"
    if not apps_init.exists():
        apps_init.write_text("")

    for relative_path, content in files.items():
        target = root / relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)

    return ScaffoldResult(
        app_dir=app_dir,
        version_dir=version_dir,
        created_shared=created_shared,
    )


@cli.command()
def startapp(
    name: Annotated[str, typer.Argument(help="App name (lowercase identifier).")],
    api_version: Annotated[
        int,
        typer.Option(
            "--api-version",
            "-V",
            help="API version to scaffold (creates a v<N> package).",
        ),
    ] = 1,
) -> None:
    """Create a new app package under the project's apps directory."""
    try:
        result = create_app(package_root(), name, api_version)
    except StartappError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    kind = "app" if result.created_shared else f"version v{api_version} for app"
    typer.echo(f"Created {kind} '{name}' at {result.version_dir}")
    typer.echo("")
    typer.echo("Manual next steps:")
    typer.echo(
        f"1. Add the router to {PACKAGE_NAME}/urls/api/v{api_version}/__init__.py."
    )
    if result.created_shared:
        typer.echo(
            f"2. Add the CLI sub-group to "
            f"{PACKAGE_NAME}/core/management/commands/__init__.py."
        )
