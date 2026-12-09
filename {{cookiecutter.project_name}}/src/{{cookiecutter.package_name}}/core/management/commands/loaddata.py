import asyncio
import importlib
import json
from typing import Annotated, Any

import typer
from sqlalchemy.exc import IntegrityError

from {{cookiecutter.package_name}}.conf import settings
from {{cookiecutter.package_name}}.db import session

cli = typer.Typer()


def _primary_key_fields(model_class: Any, pk: Any) -> dict[str, Any]:
    """Map a fixture ``pk`` onto the model's primary key column(s)."""
    table = getattr(model_class, "__table__", None)
    if table is None:
        raise ValueError(f"'{model_class.__name__}' is not a table model.")
    if pk is None:
        return {}
    columns = list(table.primary_key.columns)
    if len(columns) == 1:
        return {columns[0].name: pk}
    return dict(zip((column.name for column in columns), pk, strict=True))


async def _process(data: list[dict[str, Any]]) -> None:
    model_module = importlib.import_module("{{cookiecutter.package_name}}.models")
    async with session() as db:
        for entry in data:
            try:
                model_name = entry["model"].split(".")[-1]
                model_class = getattr(model_module, model_name)
                values = {
                    **entry["fields"],
                    **_primary_key_fields(model_class, entry.get("pk")),
                }
                obj = model_class(**values)
                db.add(obj)
                await db.commit()
            except IntegrityError:
                await db.rollback()


@cli.command()
def loaddata(
    ctx: typer.Context,
    files: Annotated[list[str], typer.Option(help="Fixture files.")],
) -> None:
    """Load JSON data into tables."""
    fixtures_dir = settings.BASE_DIR.parent / "fixtures"  # type: ignore[attr-defined]
    for file in files:
        with open(fixtures_dir / file, "r") as fp:
            data = json.load(fp)
        asyncio.run(_process(data))
