import asyncio
import bz2
import enum
import gzip
import json
import lzma
import zipfile
from datetime import UTC, date, datetime, time
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool
from sqlmodel import Field, SQLModel

from {{cookiecutter.package_name}} import models as models_module
from {{cookiecutter.package_name}}.core.management.commands import (
    dumpdata as dumpdata_module,
)
from {{cookiecutter.package_name}}.core.management.commands import (
    loaddata as loaddata_module,
)
from {{cookiecutter.package_name}}.db.models import Model


class Widget(Model, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str
    created_at: datetime


class Composite(Model, table=True):
    tenant: int = Field(primary_key=True)
    id: int = Field(primary_key=True)
    name: str


class Flavour(enum.Enum):
    SWEET = "sweet"
    SALTY = "salty"


async def _create_schema(engine: AsyncEngine) -> None:
    async with engine.begin() as connection:
        await connection.run_sync(SQLModel.metadata.create_all)


@pytest.fixture
def database(tmp_path, monkeypatch):
    engine = create_async_engine(
        f"sqlite+aiosqlite:///{tmp_path / 'dump.sqlite3'}", poolclass=NullPool
    )
    factory = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(
        dumpdata_module, "sessions", {"default": factory, "other": factory}
    )
    monkeypatch.setattr(loaddata_module, "sessions", {"default": factory})
    fixture_settings = SimpleNamespace(BASE_DIR=tmp_path / "src")
    monkeypatch.setattr(dumpdata_module, "settings", fixture_settings)
    monkeypatch.setattr(loaddata_module, "settings", fixture_settings)
    monkeypatch.setattr(models_module, "Widget", Widget, raising=False)
    monkeypatch.setattr(models_module, "Composite", Composite, raising=False)
    (tmp_path / "src").mkdir()
    asyncio.run(_create_schema(engine))
    yield factory
    asyncio.run(engine.dispose())


def seed(factory, *objects: Any) -> None:
    async def run() -> None:
        async with factory() as db:
            db.add_all(objects)
            await db.commit()

    asyncio.run(run())


def clear(factory, *models: Any) -> None:
    async def run() -> None:
        async with factory() as db:
            for model in models:
                await db.execute(delete(model))
            await db.commit()

    asyncio.run(run())


def fetch(factory, model: Any) -> list[Any]:
    async def run() -> list[Any]:
        async with factory() as db:
            return list((await db.scalars(select(model))).all())

    return asyncio.run(run())


def read_fixture(path: Path) -> Any:
    suffix = path.suffix.lower()
    if suffix == ".zip":
        with zipfile.ZipFile(path) as archive:
            return json.loads(archive.read(archive.namelist()[0]))
    if suffix == ".gz":
        with gzip.open(path, "rt", encoding="utf-8") as fp:
            return json.load(fp)
    if suffix == ".bz2":
        with bz2.open(path, "rt", encoding="utf-8") as fp:
            return json.load(fp)
    if suffix in {".xz", ".lzma"}:
        with lzma.open(path, "rt", encoding="utf-8") as fp:
            return json.load(fp)
    return json.loads(path.read_text())


def widget(widget_id: int, name: str = "widget") -> Widget:
    return Widget(
        id=widget_id, name=name, created_at=datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
    )


def test_dumpdata_serializes_all_models(cli_client, database):
    seed(database, widget(1, "one"), Composite(tenant=3, id=7, name="composite"))

    result = cli_client.invoke(dumpdata_module.cli, [])

    assert result.exit_code == 0
    assert json.loads(result.output) == [
        {"model": "{{cookiecutter.package_name}}.composite", "pk": [3, 7], "fields": {"name": "composite"}},
        {
            "model": "{{cookiecutter.package_name}}.widget",
            "pk": 1,
            "fields": {"name": "one", "created_at": "2026-01-02T03:04:05+00:00"},
        },
    ]


def test_dumpdata_selects_model_labels(cli_client, database):
    seed(database, widget(1), Composite(tenant=3, id=7, name="composite"))

    result = cli_client.invoke(
        dumpdata_module.cli, ["{{cookiecutter.package_name}}.widget", "{{cookiecutter.package_name}}.Widget", "widget"]
    )

    assert result.exit_code == 0
    assert [entry["model"] for entry in json.loads(result.output)] == ["{{cookiecutter.package_name}}.widget"]


def test_dumpdata_excludes_models(cli_client, database):
    seed(database, widget(1), Composite(tenant=3, id=7, name="composite"))

    result = cli_client.invoke(dumpdata_module.cli, ["-e", "{{cookiecutter.package_name}}.widget"])

    assert result.exit_code == 0
    assert [entry["model"] for entry in json.loads(result.output)] == [
        "{{cookiecutter.package_name}}.composite"
    ]


def test_dumpdata_excludes_whole_package(cli_client, database):
    seed(database, widget(1), Composite(tenant=3, id=7, name="composite"))

    result = cli_client.invoke(dumpdata_module.cli, ["-e", "{{cookiecutter.package_name}}"])

    assert result.exit_code == 0
    assert json.loads(result.output) == []


def test_dumpdata_filters_by_primary_keys(cli_client, database):
    seed(database, widget(1, "one"), widget(2, "two"))

    result = cli_client.invoke(dumpdata_module.cli, ["{{cookiecutter.package_name}}.widget", "--pks", "2"])

    assert result.exit_code == 0
    assert [entry["pk"] for entry in json.loads(result.output)] == [2]


def test_dumpdata_leaves_unparseable_primary_keys_to_the_database(cli_client, database):
    seed(database, widget(1))

    result = cli_client.invoke(dumpdata_module.cli, ["{{cookiecutter.package_name}}.widget", "--pks", "abc"])

    assert result.exit_code == 0
    assert json.loads(result.output) == []


@pytest.mark.parametrize(
    "filename",
    [
        "widgets.json",
        "widgets.json.gz",
        "widgets.json.bz2",
        "widgets.json.xz",
        "widgets.json.lzma",
        "widgets.json.zip",
    ],
)
def test_dumpdata_writes_fixture_files(cli_client, database, tmp_path, filename):
    seed(database, widget(1))

    result = cli_client.invoke(dumpdata_module.cli, ["-o", filename])

    assert result.exit_code == 0
    assert result.output == ""
    entries = read_fixture(tmp_path / "fixtures" / filename)
    assert entries[0]["model"] == "{{cookiecutter.package_name}}.widget"
    assert entries[0]["pk"] == 1


def test_dumpdata_writes_absolute_output(cli_client, database, tmp_path):
    seed(database, widget(1))
    target = tmp_path / "absolute.json"

    result = cli_client.invoke(dumpdata_module.cli, ["-o", str(target)])

    assert result.exit_code == 0
    assert read_fixture(target)[0]["pk"] == 1


def test_dumpdata_indents_output(cli_client, database):
    seed(database, widget(1))

    result = cli_client.invoke(dumpdata_module.cli, ["--indent", "2"])

    assert result.exit_code == 0
    assert '\n  {\n    "model": "{{cookiecutter.package_name}}.widget"' in result.output


def test_dumpdata_outputs_no_rows(cli_client, database):
    result = cli_client.invoke(dumpdata_module.cli, [])

    assert result.exit_code == 0
    assert json.loads(result.output) == []


def test_dumpdata_round_trips_with_loaddata(cli_client, database):
    seed(database, widget(1, "one"))

    dumped = cli_client.invoke(dumpdata_module.cli, ["-o", "widgets.json"])
    clear(database, Widget, Composite)
    loaded = cli_client.invoke(loaddata_module.cli, ["widgets.json"])

    assert dumped.exit_code == 0, dumped.stderr
    assert loaded.exit_code == 0, loaded.stderr
    rows = fetch(database, Widget)
    assert len(rows) == 1
    assert rows[0].id == 1
    assert rows[0].name == "one"
    assert rows[0].created_at == datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)


def test_dumpdata_rejects_unknown_model(cli_client, database):
    result = cli_client.invoke(dumpdata_module.cli, ["{{cookiecutter.package_name}}.missing"])

    assert result.exit_code == 1
    assert "Unknown model" in result.stderr


def test_dumpdata_rejects_unknown_exclude(cli_client, database):
    result = cli_client.invoke(dumpdata_module.cli, ["-e", "missing"])

    assert result.exit_code == 1
    assert "Unknown model or app" in result.stderr


def test_dumpdata_rejects_unknown_database(cli_client, database):
    result = cli_client.invoke(dumpdata_module.cli, ["--database", "missing"])

    assert result.exit_code == 1
    assert "Unknown database alias" in result.stderr


def test_dumpdata_rejects_unknown_format(cli_client, database):
    result = cli_client.invoke(dumpdata_module.cli, ["--format", "yaml"])

    assert result.exit_code == 1
    assert "Unknown serialization format" in result.stderr


def test_dumpdata_rejects_pks_with_multiple_models(cli_client, database):
    result = cli_client.invoke(
        dumpdata_module.cli, ["{{cookiecutter.package_name}}.widget", "{{cookiecutter.package_name}}.composite", "--pks", "1"]
    )

    assert result.exit_code == 1
    assert "only use --pks option with one model" in result.stderr


def test_dumpdata_rejects_pks_with_composite_primary_key(cli_client, database):
    result = cli_client.invoke(
        dumpdata_module.cli, ["{{cookiecutter.package_name}}.composite", "--pks", "3,7"]
    )

    assert result.exit_code == 1
    assert "single primary key" in result.stderr


def test_dumpdata_rejects_unsupported_output_format(cli_client, database):
    result = cli_client.invoke(dumpdata_module.cli, ["-o", "widgets.xml"])

    assert result.exit_code == 1
    assert "Unsupported fixture format" in result.stderr


def test_dumpdata_reports_unwritable_output(cli_client, database, tmp_path):
    (tmp_path / "fixtures").write_text("not a directory")

    result = cli_client.invoke(dumpdata_module.cli, ["-o", "widgets.json"])

    assert result.exit_code == 1
    assert "Could not write" in result.stderr


def test_dumpdata_reports_database_errors(cli_client, database, monkeypatch):
    class BrokenSession:
        async def __aenter__(self) -> None:
            raise SQLAlchemyError("boom")

        async def __aexit__(self, exc_type, exc, tb) -> None:
            return None

    monkeypatch.setattr(
        dumpdata_module, "sessions", {"default": lambda: BrokenSession()}
    )

    result = cli_client.invoke(dumpdata_module.cli, [])

    assert result.exit_code == 1
    assert "Unable to serialize database" in result.stderr


def test_dumpdata_wraps_unserializable_values():
    with pytest.raises(dumpdata_module.DumpDataError):
        dumpdata_module._dumps([{"value": object()}], None)


def test_json_default_converts_common_types():
    assert dumpdata_module._json_default(date(2026, 1, 2)) == "2026-01-02"
    assert dumpdata_module._json_default(time(3, 4, 5)) == "03:04:05"
    assert dumpdata_module._json_default(Decimal("1.5")) == "1.5"
    assert (
        dumpdata_module._json_default(UUID("12345678-1234-5678-1234-567812345678"))
        == "12345678-1234-5678-1234-567812345678"
    )
    assert dumpdata_module._json_default(Path("/tmp/widgets.json")) == (
        "/tmp/widgets.json"
    )
    assert dumpdata_module._json_default(Flavour.SWEET) == "sweet"
    assert dumpdata_module._json_default(b"\x01\x02") == "0102"

    with pytest.raises(TypeError):
        dumpdata_module._json_default(object())
