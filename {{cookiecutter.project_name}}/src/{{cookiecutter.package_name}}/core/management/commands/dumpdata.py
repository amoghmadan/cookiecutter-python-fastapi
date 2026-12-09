import asyncio
import bz2
import enum
import gzip
import importlib
import json
import lzma
import zipfile
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any
from uuid import UUID

import typer
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import SQLModel

from {{cookiecutter.package_name}}.conf import settings
from {{cookiecutter.package_name}}.db import DEFAULT_DB_ALIAS, sessions

PACKAGE_NAME = "{{cookiecutter.package_name}}"

OUTPUT_SUFFIXES: tuple[str, ...] = (
    "",
    ".json",
    ".gz",
    ".bz2",
    ".xz",
    ".lzma",
    ".zip",
)

cli = typer.Typer()


class DumpDataError(Exception):
    """Raised when fixtures cannot be dumped."""


def _model_registry(model_module: Any) -> dict[str, Any]:
    """Map case-insensitive model names to the tables exported by models."""
    registry: dict[str, Any] = {}
    for name in dir(model_module):
        candidate = getattr(model_module, name)
        if (
            isinstance(candidate, type)
            and issubclass(candidate, SQLModel)
            and getattr(candidate, "__table__", None) is not None
        ):
            registry[name.casefold()] = candidate
    return registry


def _resolve_model(label: str, registry: dict[str, Any]) -> Any:
    """Resolve a fixture model label such as ``app.widget`` or ``widget``."""
    model_class = registry.get(label.split(".")[-1].casefold())
    if model_class is None:
        raise DumpDataError(f"Unknown model: {label}")
    return model_class


def _resolve_excludes(excludes: list[str], registry: dict[str, Any]) -> set[Any]:
    """Resolve ``--exclude`` labels to model classes."""
    excluded: set[Any] = set()
    package_labels = {
        PACKAGE_NAME.casefold(),
        f"{PACKAGE_NAME}.models".casefold(),
    }
    for label in excludes:
        model_class = registry.get(label.split(".")[-1].casefold())
        if model_class is not None:
            excluded.add(model_class)
        elif label.casefold() in package_labels:
            excluded.update(registry.values())
        else:
            raise DumpDataError(f"Unknown model or app: {label}")
    return excluded


def _select_models(
    labels: list[str], registry: dict[str, Any], excludes: list[str]
) -> list[Any]:
    """Select the table models to serialize."""
    if labels:
        selected: list[Any] = []
        for label in labels:
            model_class = _resolve_model(label, registry)
            if model_class not in selected:
                selected.append(model_class)
    else:
        selected = sorted(
            registry.values(), key=lambda model: model.__name__.casefold()
        )

    excluded = _resolve_excludes(excludes, registry)
    return [model for model in selected if model not in excluded]


def _primary_key_columns(model_class: Any) -> list[Any]:
    return list(model_class.__table__.primary_key.columns)


def _parse_pks(model_class: Any, raw: str) -> list[Any]:
    """Parse ``--pks`` values using the primary key column's Python type."""
    columns = _primary_key_columns(model_class)
    if len(columns) != 1:
        raise DumpDataError("You can only use --pks option with a single primary key.")
    column_type = columns[0].type
    values: list[Any] = []
    for value in raw.split(","):
        value = value.strip()
        try:
            values.append(column_type.python_type(value))
        except AttributeError, NotImplementedError, TypeError, ValueError:
            values.append(value)
    return values


def _json_default(value: Any) -> Any:
    """Convert common SQLAlchemy values into JSON-compatible ones."""
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, (Decimal, UUID, Path)):
        return str(value)
    if isinstance(value, enum.Enum):
        return value.value
    if isinstance(value, bytes):
        return value.hex()
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def _serialize(model_class: Any, obj: Any) -> dict[str, Any]:
    """Serialize one row into Django's fixture format."""
    table = model_class.__table__
    primary_key = {column.name for column in table.primary_key.columns}
    fields = {
        column.name: getattr(obj, column.name)
        for column in table.columns
        if column.name not in primary_key
    }
    pk = obj.pk
    return {
        "model": f"{PACKAGE_NAME}.{model_class.__name__.casefold()}",
        "pk": list(pk) if isinstance(pk, tuple) else pk,
        "fields": fields,
    }


async def _collect(
    labels: list[str], database: str, excludes: list[str], pks: str | None
) -> list[dict[str, Any]]:
    """Read the database and return fixture entries."""
    if database not in sessions:
        raise DumpDataError(
            f"Unknown database alias '{database}'. Available: {', '.join(sessions)}."
        )

    model_module = importlib.import_module(f"{PACKAGE_NAME}.models")
    registry = _model_registry(model_module)
    selected = _select_models(labels, registry, excludes)
    if pks and len(selected) != 1:
        raise DumpDataError("You can only use --pks option with one model.")

    entries: list[dict[str, Any]] = []
    try:
        async with sessions[database]() as db:
            for model_class in selected:
                columns = _primary_key_columns(model_class)
                statement = select(model_class).order_by(*columns)
                if pks:
                    statement = statement.where(
                        columns[0].in_(_parse_pks(model_class, pks))
                    )
                for obj in (await db.scalars(statement)).all():
                    entries.append(_serialize(model_class, obj))
    except SQLAlchemyError as exc:
        raise DumpDataError(f"Unable to serialize database: {exc}") from exc

    return entries


def _fixture_path(output: str) -> Path:
    """Resolve an output path against the project's fixtures directory."""
    path = Path(output)
    if path.is_absolute():
        return path
    fixtures_dir = settings.BASE_DIR.parent / "fixtures"  # type: ignore[attr-defined]
    return fixtures_dir / path


def _dumps(data: list[dict[str, Any]], indent: int | None) -> str:
    try:
        return json.dumps(
            data, indent=indent, default=_json_default, ensure_ascii=False
        )
    except TypeError as exc:
        raise DumpDataError(f"Unable to serialize database: {exc}") from exc


def _write_output(path: Path, data: list[dict[str, Any]], indent: int | None) -> None:
    """Write fixtures as plain or compressed JSON."""
    suffix = path.suffix.lower()
    if suffix not in OUTPUT_SUFFIXES:
        raise DumpDataError(f"Unsupported fixture format: '{path.suffix}'.")

    text = _dumps(data, indent) + "\n"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        if suffix == ".zip":
            with zipfile.ZipFile(
                path, "w", compression=zipfile.ZIP_DEFLATED
            ) as archive:
                archive.writestr(f"{path.stem}.json", text)
        elif suffix == ".gz":
            with gzip.open(path, "wt", encoding="utf-8") as fp:
                fp.write(text)
        elif suffix == ".bz2":
            with bz2.open(path, "wt", encoding="utf-8") as fp:
                fp.write(text)
        elif suffix in {".xz", ".lzma"}:
            with lzma.open(path, "wt", encoding="utf-8") as fp:
                fp.write(text)
        else:
            path.write_text(text, encoding="utf-8")
    except OSError as exc:
        raise DumpDataError(f"Could not write '{path}': {exc}") from exc


@cli.command()
def dumpdata(
    labels: Annotated[
        list[str] | None,
        typer.Argument(help="Restrict output to these model labels."),
    ] = None,
    output_format: Annotated[
        str,
        typer.Option("--format", help="Output serialization format."),
    ] = "json",
    indent: Annotated[
        int | None,
        typer.Option("--indent", help="Pretty-print with this indent level."),
    ] = None,
    database: Annotated[
        str,
        typer.Option("--database", "-d", help="Database alias to dump from."),
    ] = DEFAULT_DB_ALIAS,
    exclude: Annotated[
        list[str] | None,
        typer.Option("--exclude", "-e", help="Model or app label to exclude."),
    ] = None,
    pks: Annotated[
        str | None,
        typer.Option("--pks", help="Only dump these comma-separated primary keys."),
    ] = None,
    output: Annotated[
        str | None,
        typer.Option("--output", "-o", help="Write fixtures to this file."),
    ] = None,
) -> None:
    """Output the contents of the database as JSON fixtures."""
    try:
        if output_format != "json":
            raise DumpDataError(f"Unknown serialization format: {output_format}")
        data = asyncio.run(_collect(labels or [], database, exclude or [], pks))
        if output:
            _write_output(_fixture_path(output), data, indent)
        else:
            typer.echo(_dumps(data, indent))
    except DumpDataError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc
