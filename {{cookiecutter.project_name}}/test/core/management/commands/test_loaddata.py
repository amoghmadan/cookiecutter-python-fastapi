import bz2
import enum
import gzip
import json
import lzma
import zipfile
from datetime import date, datetime, time
from decimal import Decimal
from types import SimpleNamespace
from typing import Self
from uuid import UUID

import pytest
from sqlalchemy import (
    Column,
    Date,
    DateTime,
    Enum,
    Float,
    Integer,
    LargeBinary,
    Numeric,
    Time,
    Uuid,
)
from sqlalchemy.exc import IntegrityError

from {{cookiecutter.package_name}} import models as models_module
from {{cookiecutter.package_name}}.core.management.commands import loaddata as loaddata_module


class FakeColumn:
    def __init__(self, name: str) -> None:
        self.name = name


class FakeTable:
    def __init__(self, *primary_key: str, columns: tuple[str, ...] = ()) -> None:
        self.primary_key = SimpleNamespace(
            columns=[FakeColumn(name) for name in primary_key]
        )
        self.columns = dict.fromkeys((*primary_key, *columns))


class Widget:
    __table__ = FakeTable("id", columns=("name",))

    def __init__(self, **fields: object) -> None:
        self.fields = fields
        for name, value in fields.items():
            setattr(self, name, value)


class Composite(Widget):
    __table__ = FakeTable("tenant", "id", columns=("name",))


class Plain:
    def __init__(self, **fields: object) -> None:
        self.fields = fields


class Strict:
    __table__ = FakeTable("id", columns=("name",))

    def __init__(self, **fields: object) -> None:
        raise ValueError("invalid field")


class RecordingSession:
    def __init__(self, fail_flush: bool = False, fail_commit: bool = False) -> None:
        self.fail_flush = fail_flush
        self.fail_commit = fail_commit
        self.added: list[Widget] = []
        self.flushed = 0
        self.committed = False
        self.rolled_back = False

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        return None

    async def merge(self, obj: Widget) -> Widget:
        self.added.append(obj)
        return obj

    async def flush(self) -> None:
        if self.fail_flush:
            raise IntegrityError("INSERT", {}, Exception("duplicate"))
        self.flushed += 1

    async def commit(self) -> None:
        if self.fail_commit:
            raise IntegrityError("COMMIT", {}, Exception("duplicate"))
        self.committed = True

    async def rollback(self) -> None:
        self.rolled_back = True


def setup(tmp_path, monkeypatch, session: RecordingSession | None = None):
    (tmp_path / "src").mkdir()
    recording = session or RecordingSession()
    monkeypatch.setattr(
        loaddata_module, "settings", SimpleNamespace(BASE_DIR=tmp_path / "src")
    )
    monkeypatch.setattr(loaddata_module, "sessions", {"default": lambda: recording})
    monkeypatch.setattr(models_module, "Widget", Widget, raising=False)
    monkeypatch.setattr(models_module, "Composite", Composite, raising=False)
    monkeypatch.setattr(models_module, "Plain", Plain, raising=False)
    monkeypatch.setattr(models_module, "Strict", Strict, raising=False)
    return recording


def write_fixture(tmp_path, name: str, entries: object, compress: str | None = None):
    fixtures = tmp_path / "fixtures"
    fixtures.mkdir(exist_ok=True)
    path = fixtures / name
    text = json.dumps(entries)
    if compress == "gz":
        with gzip.open(path, "wt", encoding="utf-8") as fp:
            fp.write(text)
    elif compress == "bz2":
        with bz2.open(path, "wt", encoding="utf-8") as fp:
            fp.write(text)
    elif compress == "xz":
        with lzma.open(path, "wt", encoding="utf-8") as fp:
            fp.write(text)
    else:
        path.write_text(text)
    return path


def write_zip_fixture(tmp_path, name: str, entries: object, extra: bool = False):
    fixtures = tmp_path / "fixtures"
    fixtures.mkdir(exist_ok=True)
    path = fixtures / name
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("fixture.json", json.dumps(entries))
        if extra:
            archive.writestr("extra.json", "[]")
    return path


def test_loaddata_installs_fixture(cli_client, tmp_path, monkeypatch):
    recording = setup(tmp_path, monkeypatch)
    write_fixture(
        tmp_path,
        "widgets.json",
        [
            {
                "model": "{{cookiecutter.package_name}}.Widget",
                "pk": 7,
                "fields": {"name": "w"},
            }
        ],
    )

    result = cli_client.invoke(loaddata_module.cli, ["widgets.json"])

    assert result.exit_code == 0
    assert recording.committed
    assert recording.flushed == 1
    assert recording.added[0].fields == {"id": 7, "name": "w"}
    assert "Installed 1 object(s) from 1 fixture(s)" in result.output


def test_loaddata_resolves_label_without_extension(cli_client, tmp_path, monkeypatch):
    recording = setup(tmp_path, monkeypatch)
    write_fixture(
        tmp_path,
        "widgets.json",
        [
            {
                "model": "{{cookiecutter.package_name}}.Widget",
                "pk": 1,
                "fields": {"name": "w"},
            }
        ],
    )

    result = cli_client.invoke(loaddata_module.cli, ["widgets"])

    assert result.exit_code == 0
    assert len(recording.added) == 1


def test_loaddata_maps_composite_primary_key(cli_client, tmp_path, monkeypatch):
    recording = setup(tmp_path, monkeypatch)
    write_fixture(
        tmp_path,
        "composite.json",
        [
            {
                "model": "{{cookiecutter.package_name}}.Composite",
                "pk": [3, 7],
                "fields": {"name": "w"},
            }
        ],
    )

    result = cli_client.invoke(loaddata_module.cli, ["composite.json"])

    assert result.exit_code == 0
    assert recording.added[0].fields == {"id": 7, "name": "w", "tenant": 3}


def test_loaddata_rejects_wrong_composite_pk_length(cli_client, tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch)
    write_fixture(
        tmp_path,
        "composite.json",
        [
            {
                "model": "{{cookiecutter.package_name}}.Composite",
                "pk": [3],
                "fields": {"name": "w"},
            }
        ],
    )

    result = cli_client.invoke(loaddata_module.cli, ["composite.json"])

    assert result.exit_code == 1
    assert "primary key columns" in result.stderr


def test_loaddata_rejects_scalar_composite_pk(cli_client, tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch)
    write_fixture(
        tmp_path,
        "composite.json",
        [
            {
                "model": "{{cookiecutter.package_name}}.Composite",
                "pk": 7,
                "fields": {"name": "w"},
            }
        ],
    )

    result = cli_client.invoke(loaddata_module.cli, ["composite.json"])

    assert result.exit_code == 1
    assert "fixture 'pk' must be a list" in result.stderr


def test_loaddata_leaves_null_pk_to_the_database(cli_client, tmp_path, monkeypatch):
    recording = setup(tmp_path, monkeypatch)
    write_fixture(
        tmp_path,
        "widgets.json",
        [
            {
                "model": "{{cookiecutter.package_name}}.Widget",
                "pk": None,
                "fields": {"name": "w"},
            }
        ],
    )

    result = cli_client.invoke(loaddata_module.cli, ["widgets.json"])

    assert result.exit_code == 0
    assert recording.added[0].fields == {"name": "w"}
    assert not hasattr(recording.added[0], "id")


def test_loaddata_rejects_unknown_model(cli_client, tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch)
    write_fixture(
        tmp_path,
        "missing.json",
        [
            {
                "model": "{{cookiecutter.package_name}}.Missing",
                "pk": 1,
                "fields": {},
            }
        ],
    )

    result = cli_client.invoke(loaddata_module.cli, ["missing.json"])

    assert result.exit_code == 1
    assert "Unknown model" in result.stderr


def test_loaddata_ignores_unknown_model(cli_client, tmp_path, monkeypatch):
    recording = setup(tmp_path, monkeypatch)
    write_fixture(
        tmp_path,
        "missing.json",
        [
            {
                "model": "{{cookiecutter.package_name}}.Missing",
                "pk": 1,
                "fields": {},
            }
        ],
    )

    result = cli_client.invoke(loaddata_module.cli, ["-i", "missing.json"])

    assert result.exit_code == 0
    assert recording.added == []
    assert "Installed 0 object(s) (of 1) from 1 fixture(s)" in result.output


def test_loaddata_ignores_unknown_fields(cli_client, tmp_path, monkeypatch):
    recording = setup(tmp_path, monkeypatch)
    write_fixture(
        tmp_path,
        "widgets.json",
        [
            {
                "model": "{{cookiecutter.package_name}}.Widget",
                "pk": 7,
                "fields": {"name": "w", "legacy": True},
            }
        ],
    )

    result = cli_client.invoke(loaddata_module.cli, ["-i", "widgets.json"])

    assert result.exit_code == 0
    assert recording.added[0].fields == {"id": 7, "name": "w"}


def test_loaddata_rejects_non_table_model(cli_client, tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch)
    write_fixture(
        tmp_path,
        "plain.json",
        [
            {
                "model": "{{cookiecutter.package_name}}.Plain",
                "pk": 1,
                "fields": {},
            }
        ],
    )

    result = cli_client.invoke(loaddata_module.cli, ["plain.json"])

    assert result.exit_code == 1
    assert "Unknown model" in result.stderr


def test_loaddata_uses_requested_database(cli_client, tmp_path, monkeypatch):
    default = setup(tmp_path, monkeypatch)
    other = RecordingSession()
    monkeypatch.setattr(
        loaddata_module,
        "sessions",
        {"default": lambda: default, "other": lambda: other},
    )
    write_fixture(
        tmp_path,
        "widgets.json",
        [
            {
                "model": "{{cookiecutter.package_name}}.Widget",
                "pk": 1,
                "fields": {"name": "w"},
            }
        ],
    )

    result = cli_client.invoke(
        loaddata_module.cli, ["--database", "other", "widgets.json"]
    )

    assert result.exit_code == 0
    assert other.committed
    assert not default.committed


def test_loaddata_rejects_unknown_database(cli_client, tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch)

    result = cli_client.invoke(
        loaddata_module.cli, ["--database", "missing", "widgets.json"]
    )

    assert result.exit_code == 1
    assert "Unknown database alias" in result.stderr


def test_loaddata_rejects_missing_fixture(cli_client, tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch)

    result = cli_client.invoke(loaddata_module.cli, ["missing.json"])

    assert result.exit_code == 1
    assert "No fixture named" in result.stderr


def test_loaddata_rolls_back_on_integrity_error(cli_client, tmp_path, monkeypatch):
    recording = setup(tmp_path, monkeypatch, session=RecordingSession(fail_flush=True))
    write_fixture(
        tmp_path,
        "widgets.json",
        [
            {
                "model": "{{cookiecutter.package_name}}.Widget",
                "pk": 1,
                "fields": {"name": "w"},
            }
        ],
    )

    result = cli_client.invoke(loaddata_module.cli, ["widgets.json"])

    assert result.exit_code == 1
    assert recording.rolled_back
    assert "Could not load" in result.stderr


def test_loaddata_reads_gzip_fixture(cli_client, tmp_path, monkeypatch):
    recording = setup(tmp_path, monkeypatch)
    write_fixture(
        tmp_path,
        "widgets.json.gz",
        [
            {
                "model": "{{cookiecutter.package_name}}.Widget",
                "pk": 1,
                "fields": {"name": "w"},
            }
        ],
        compress="gz",
    )

    result = cli_client.invoke(loaddata_module.cli, ["widgets.json.gz"])

    assert result.exit_code == 0
    assert len(recording.added) == 1


def test_loaddata_rejects_invalid_json(cli_client, tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch)
    fixtures = tmp_path / "fixtures"
    fixtures.mkdir()
    (fixtures / "broken.json").write_text("{")

    result = cli_client.invoke(loaddata_module.cli, ["broken.json"])

    assert result.exit_code == 1
    assert "Invalid JSON" in result.stderr


def test_loaddata_rejects_corrupt_archive(cli_client, tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch)
    fixtures = tmp_path / "fixtures"
    fixtures.mkdir()
    (fixtures / "broken.json.gz").write_bytes(b"not a gzip archive")

    result = cli_client.invoke(loaddata_module.cli, ["broken.json.gz"])

    assert result.exit_code == 1
    assert "Could not read" in result.stderr


def test_loaddata_counts_multiple_fixtures(cli_client, tmp_path, monkeypatch):
    recording = setup(tmp_path, monkeypatch)
    for name, pk in (("first.json", 1), ("second.json", 2)):
        write_fixture(
            tmp_path,
            name,
            [
                {
                    "model": "{{cookiecutter.package_name}}.Widget",
                    "pk": pk,
                    "fields": {"name": name},
                }
            ],
        )

    result = cli_client.invoke(loaddata_module.cli, ["first.json", "second.json"])

    assert result.exit_code == 0
    assert len(recording.added) == 2
    assert "Installed 2 object(s) from 2 fixture(s)" in result.output


def test_loaddata_reads_bz2_fixture(cli_client, tmp_path, monkeypatch):
    recording = setup(tmp_path, monkeypatch)
    write_fixture(
        tmp_path,
        "widgets.json.bz2",
        [
            {
                "model": "{{cookiecutter.package_name}}.Widget",
                "pk": 1,
                "fields": {"name": "w"},
            }
        ],
        compress="bz2",
    )

    result = cli_client.invoke(loaddata_module.cli, ["widgets.json.bz2"])

    assert result.exit_code == 0
    assert len(recording.added) == 1


def test_loaddata_reads_xz_fixture(cli_client, tmp_path, monkeypatch):
    recording = setup(tmp_path, monkeypatch)
    write_fixture(
        tmp_path,
        "widgets.json.xz",
        [
            {
                "model": "{{cookiecutter.package_name}}.Widget",
                "pk": 1,
                "fields": {"name": "w"},
            }
        ],
        compress="xz",
    )

    result = cli_client.invoke(loaddata_module.cli, ["widgets.json.xz"])

    assert result.exit_code == 0
    assert len(recording.added) == 1


def test_loaddata_reads_zip_fixture(cli_client, tmp_path, monkeypatch):
    recording = setup(tmp_path, monkeypatch)
    write_zip_fixture(
        tmp_path,
        "widgets.zip",
        [
            {
                "model": "{{cookiecutter.package_name}}.Widget",
                "pk": 1,
                "fields": {"name": "w"},
            }
        ],
    )

    result = cli_client.invoke(loaddata_module.cli, ["widgets.zip"])

    assert result.exit_code == 0
    assert len(recording.added) == 1


def test_loaddata_rejects_zip_with_multiple_files(cli_client, tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch)
    write_zip_fixture(tmp_path, "widgets.zip", [], extra=True)

    result = cli_client.invoke(loaddata_module.cli, ["widgets.zip"])

    assert result.exit_code == 1
    assert "must contain exactly one file" in result.stderr


def test_loaddata_rejects_unsupported_format(cli_client, tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch)
    fixtures = tmp_path / "fixtures"
    fixtures.mkdir()
    (fixtures / "widgets.xml").write_text("[]")

    result = cli_client.invoke(loaddata_module.cli, ["widgets.xml"])

    assert result.exit_code == 1
    assert "Unsupported fixture format" in result.stderr


def test_loaddata_rejects_non_list_fixture(cli_client, tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch)
    write_fixture(tmp_path, "widgets.json", {})

    result = cli_client.invoke(loaddata_module.cli, ["widgets.json"])

    assert result.exit_code == 1
    assert "must contain a JSON list" in result.stderr


def test_loaddata_rejects_non_object_entry(cli_client, tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch)
    write_fixture(tmp_path, "widgets.json", [1])

    result = cli_client.invoke(loaddata_module.cli, ["widgets.json"])

    assert result.exit_code == 1
    assert "Fixture entries must be JSON objects" in result.stderr


def test_loaddata_rejects_missing_model_label(cli_client, tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch)
    write_fixture(tmp_path, "widgets.json", [{"pk": 1, "fields": {}}])

    result = cli_client.invoke(loaddata_module.cli, ["widgets.json"])

    assert result.exit_code == 1
    assert "missing a 'model' label" in result.stderr


def test_loaddata_rejects_invalid_fields(cli_client, tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch)
    write_fixture(
        tmp_path,
        "widgets.json",
        [
            {
                "model": "{{cookiecutter.package_name}}.Widget",
                "pk": 1,
                "fields": ["not", "a", "dict"],
            }
        ],
    )

    result = cli_client.invoke(loaddata_module.cli, ["widgets.json"])

    assert result.exit_code == 1
    assert "invalid 'fields'" in result.stderr


def test_loaddata_reports_model_construction_error(cli_client, tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch)
    write_fixture(
        tmp_path,
        "strict.json",
        [
            {
                "model": "{{cookiecutter.package_name}}.Strict",
                "pk": 1,
                "fields": {"name": "w"},
            }
        ],
    )

    result = cli_client.invoke(loaddata_module.cli, ["strict.json"])

    assert result.exit_code == 1
    assert "Could not create" in result.stderr


def test_loaddata_rolls_back_on_commit_error(cli_client, tmp_path, monkeypatch):
    recording = setup(tmp_path, monkeypatch, session=RecordingSession(fail_commit=True))
    write_fixture(
        tmp_path,
        "widgets.json",
        [
            {
                "model": "{{cookiecutter.package_name}}.Widget",
                "pk": 1,
                "fields": {"name": "w"},
            }
        ],
    )

    result = cli_client.invoke(loaddata_module.cli, ["widgets.json"])

    assert result.exit_code == 1
    assert recording.rolled_back
    assert "Could not commit fixtures" in result.stderr


class Flavour(enum.Enum):
    SWEET = "sweet"


def test_loaddata_coerces_serialized_values():
    assert loaddata_module._coerce_value(
        Column(DateTime()), "2026-01-02T03:04:05+00:00"
    ) == datetime.fromisoformat("2026-01-02T03:04:05+00:00")
    assert loaddata_module._coerce_value(Column(Date()), "2026-01-02") == date(
        2026, 1, 2
    )
    assert loaddata_module._coerce_value(Column(Time()), "03:04:05") == time(3, 4, 5)
    assert loaddata_module._coerce_value(
        Column(Uuid()), "12345678-1234-5678-1234-567812345678"
    ) == UUID("12345678-1234-5678-1234-567812345678")
    assert loaddata_module._coerce_value(Column(Numeric()), "1.5") == Decimal("1.5")
    assert loaddata_module._coerce_value(Column(LargeBinary()), "0102") == b"\x01\x02"
    assert loaddata_module._coerce_value(Column(Enum(Flavour)), "sweet") is (
        Flavour.SWEET
    )
    assert loaddata_module._coerce_value(Column(Integer()), "7") == 7
    assert loaddata_module._coerce_value(Column(Float()), "1.5") == 1.5
    assert loaddata_module._coerce_value(Column(Integer()), "not-a-number") == (
        "not-a-number"
    )


def test_loaddata_primary_key_fields_rejects_non_table_models():
    with pytest.raises(ValueError, match="not a table model"):
        loaddata_module._primary_key_fields(Plain, 1)
