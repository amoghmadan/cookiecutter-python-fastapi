import asyncio
import bz2
import enum
import gzip
import importlib
import io
import json
import lzma
import zipfile
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any
from uuid import UUID

import typer
from sqlalchemy import types as sa_types
from sqlalchemy.exc import SQLAlchemyError

from {{cookiecutter.package_name}}.conf import settings
from {{cookiecutter.package_name}}.db import DEFAULT_DB_ALIAS, sessions

PACKAGE_NAME = "{{cookiecutter.package_name}}"

FIXTURE_SUFFIXES: tuple[str, ...] = (
    ".json",
    ".json.gz",
    ".json.bz2",
    ".json.xz",
    ".json.lzma",
    ".json.zip",
)

cli = typer.Typer()


class FixtureError(Exception):
    """Raised when fixtures cannot be installed."""


def _resolve_fixture(label: str, fixtures_dir: Path) -> Path:
    """Resolve a fixture label to a file in the project's fixtures directory."""
    path = Path(label)
    candidates = [path] if path.is_absolute() else [fixtures_dir / path]
    if not path.suffix:
        candidates += [
            candidate.with_name(candidate.name + suffix)
            for candidate in list(candidates)
            for suffix in FIXTURE_SUFFIXES
        ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise FixtureError(f"No fixture named '{label}' found in '{fixtures_dir}'.")


def _read_fixture(path: Path) -> list[Any]:
    """Read a JSON fixture, optionally compressed with gz, bz2, xz, lzma or zip."""
    suffix = path.suffix.lower()
    try:
        if suffix == ".zip":
            with zipfile.ZipFile(path) as archive:
                names = archive.namelist()
                if len(names) != 1:
                    raise FixtureError(
                        f"Zip fixture '{path}' must contain exactly one file."
                    )
                with archive.open(names[0]) as fp:
                    data = json.load(io.TextIOWrapper(fp, encoding="utf-8"))
        elif suffix == ".gz":
            with gzip.open(path, "rt", encoding="utf-8") as fp:
                data = json.load(fp)
        elif suffix == ".bz2":
            with bz2.open(path, "rt", encoding="utf-8") as fp:
                data = json.load(fp)
        elif suffix in {".xz", ".lzma"}:
            with lzma.open(path, "rt", encoding="utf-8") as fp:
                data = json.load(fp)
        elif suffix in {"", ".json"}:
            with path.open("r", encoding="utf-8") as fp:
                data = json.load(fp)
        else:
            raise FixtureError(f"Unsupported fixture format: '{path.suffix}'.")
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise FixtureError(f"Invalid JSON in '{path}': {exc}") from exc
    except (OSError, zipfile.BadZipFile, lzma.LZMAError) as exc:
        raise FixtureError(f"Could not read '{path}': {exc}") from exc

    if not isinstance(data, list):
        raise FixtureError(f"Fixture '{path}' must contain a JSON list.")
    return data


def _coerce_value(column: Any, value: Any) -> Any:
    """Convert a serialized fixture value into the column's Python type."""
    if not isinstance(value, str):
        return value
    column_type = getattr(column, "type", None)
    if column_type is None:
        return value
    try:
        sql_type = (
            column_type.impl
            if isinstance(column_type, sa_types.TypeDecorator)
            else column_type
        )
        if isinstance(sql_type, sa_types.DateTime):
            return datetime.fromisoformat(value)
        if isinstance(sql_type, sa_types.Date):
            return date.fromisoformat(value)
        if isinstance(sql_type, sa_types.Time):
            return time.fromisoformat(value)
        if isinstance(sql_type, sa_types.Uuid):
            return UUID(value)
        if isinstance(sql_type, sa_types.Numeric):
            return Decimal(value)
        if isinstance(sql_type, sa_types.LargeBinary):
            return bytes.fromhex(value)
        if isinstance(sql_type, sa_types.Enum) and sql_type.enum_class:
            return sql_type.enum_class(value)
        python_type = sql_type.python_type
        if python_type in (int, float):
            return python_type(value)
        if isinstance(python_type, type) and issubclass(python_type, enum.Enum):
            return python_type(value)
    except AttributeError, NotImplementedError, TypeError, ValueError:
        return value
    return value


def _coerce_fields(model_class: Any, fields: dict[str, Any]) -> dict[str, Any]:
    """Convert fixture field values using the model's column types."""
    columns = model_class.__table__.columns
    return {
        name: _coerce_value(columns[name], value) if name in columns else value
        for name, value in fields.items()
    }


def _primary_key_fields(model_class: Any, pk: Any) -> dict[str, Any]:
    """Map a fixture ``pk`` onto the model's primary key column(s)."""
    table = getattr(model_class, "__table__", None)
    if table is None:
        raise ValueError(f"'{model_class.__name__}' is not a table model.")
    if pk is None:
        return {}
    columns = list(table.primary_key.columns)
    if len(columns) == 1:
        return {columns[0].name: _coerce_value(columns[0], pk)}
    if not isinstance(pk, (list, tuple)):
        raise FixtureError(
            f"'{model_class.__name__}' has a composite primary key; "
            "fixture 'pk' must be a list."
        )
    try:
        return {
            column.name: _coerce_value(column, value)
            for column, value in zip(columns, pk, strict=True)
        }
    except ValueError as exc:
        raise FixtureError(
            f"'{model_class.__name__}' has {len(columns)} primary key columns "
            f"but fixture 'pk' has {len(pk)} values."
        ) from exc


def _find_model(model_module: Any, label: str) -> Any | None:
    """Find a table model by label, ignoring case like Django does."""
    model_name = label.split(".")[-1].casefold()
    for name in dir(model_module):
        if name.casefold() != model_name:
            continue
        candidate = getattr(model_module, name)
        if (
            isinstance(candidate, type)
            and getattr(candidate, "__table__", None) is not None
        ):
            return candidate
    return None


def _build_object(
    model_module: Any, entry: Any, ignore_nonexistent: bool
) -> tuple[Any | None, str]:
    """Build a model instance from a fixture entry."""
    if not isinstance(entry, dict):
        raise FixtureError("Fixture entries must be JSON objects.")
    label = entry.get("model")
    if not isinstance(label, str):
        raise FixtureError("Fixture entry is missing a 'model' label.")

    model_class = _find_model(model_module, label)
    if model_class is None:
        if ignore_nonexistent:
            return None, label
        raise FixtureError(f"Unknown model '{label}'.")

    fields = entry.get("fields") or {}
    if not isinstance(fields, dict):
        raise FixtureError(f"Fixture entry for '{label}' has invalid 'fields'.")

    if ignore_nonexistent:
        columns = set(model_class.__table__.columns.keys())
        fields = {name: value for name, value in fields.items() if name in columns}

    values = {
        **_coerce_fields(model_class, fields),
        **_primary_key_fields(model_class, entry.get("pk")),
    }
    try:
        obj = model_class(**values)
    except (TypeError, ValueError) as exc:
        raise FixtureError(
            f"Could not create {label}(pk={entry.get('pk')}): {exc}"
        ) from exc
    return obj, label


async def _loaddata(
    labels: list[str], database: str, ignore_nonexistent: bool
) -> tuple[int, int, int]:
    """Install fixtures and return (fixtures, loaded objects, total objects)."""
    if database not in sessions:
        raise FixtureError(
            f"Unknown database alias '{database}'. Available: {', '.join(sessions)}."
        )

    fixtures_dir = settings.BASE_DIR.parent / "fixtures"  # type: ignore[attr-defined]
    files = [_resolve_fixture(label, fixtures_dir) for label in labels]
    model_module = importlib.import_module(f"{PACKAGE_NAME}.models")

    loaded_count = 0
    fixture_object_count = 0
    async with sessions[database]() as db:
        try:
            for path in files:
                for entry in _read_fixture(path):
                    fixture_object_count += 1
                    obj, label = _build_object(model_module, entry, ignore_nonexistent)
                    if obj is None:
                        continue
                    await db.merge(obj)
                    try:
                        await db.flush()
                    except SQLAlchemyError as exc:
                        raise FixtureError(
                            f"Could not load {label}(pk={entry.get('pk')}): {exc}"
                        ) from exc
                    loaded_count += 1
            try:
                await db.commit()
            except SQLAlchemyError as exc:
                raise FixtureError(f"Could not commit fixtures: {exc}") from exc
        except FixtureError:
            await db.rollback()
            raise

    return len(files), loaded_count, fixture_object_count


@cli.command()
def loaddata(
    fixtures: Annotated[list[str], typer.Argument(help="Fixture labels or paths.")],
    database: Annotated[
        str,
        typer.Option("--database", "-d", help="Database alias to load into."),
    ] = DEFAULT_DB_ALIAS,
    ignore_nonexistent: Annotated[
        bool,
        typer.Option(
            "--ignorenonexistent",
            "-i",
            help="Skip entries for unknown models and fields.",
        ),
    ] = False,
) -> None:
    """Installs the named fixture(s) in the database."""
    try:
        fixture_count, loaded_count, fixture_object_count = asyncio.run(
            _loaddata(fixtures, database, ignore_nonexistent)
        )
    except FixtureError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    if loaded_count == fixture_object_count:
        typer.echo(
            f"Installed {loaded_count} object(s) from {fixture_count} fixture(s)"
        )
    else:
        typer.echo(
            f"Installed {loaded_count} object(s) (of {fixture_object_count}) "
            f"from {fixture_count} fixture(s)"
        )
