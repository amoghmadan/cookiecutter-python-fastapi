import json
from types import SimpleNamespace
from typing import Self

from sqlalchemy.exc import IntegrityError

from {{cookiecutter.package_name}} import models as models_module
from {{cookiecutter.package_name}}.core.management.commands import loaddata as loaddata_module


class FakeColumn:
    def __init__(self, name: str) -> None:
        self.name = name


class FakeTable:
    def __init__(self, *primary_key: str) -> None:
        self.primary_key = SimpleNamespace(
            columns=[FakeColumn(name) for name in primary_key]
        )


class Widget:
    __table__ = FakeTable("id")

    def __init__(self, **fields: object) -> None:
        self.fields = fields
        for name, value in fields.items():
            setattr(self, name, value)


class Composite(Widget):
    __table__ = FakeTable("tenant", "id")


class Plain:
    def __init__(self, **fields: object) -> None:
        self.fields = fields


class RecordingSession:
    def __init__(self, fail_commit: bool = False) -> None:
        self.fail_commit = fail_commit
        self.added: list[Widget] = []
        self.committed = False
        self.rolled_back = False

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        return None

    def add(self, obj: Widget) -> None:
        self.added.append(obj)

    async def commit(self) -> None:
        if self.fail_commit:
            raise IntegrityError("INSERT", {}, Exception("duplicate"))
        self.committed = True

    async def rollback(self) -> None:
        self.rolled_back = True


def setup_fixture(
    tmp_path,
    monkeypatch,
    *,
    entries: list[dict[str, object]] | None = None,
    filename: str = "widgets.json",
    model: type = Widget,
    model_name: str = "Widget",
    fail_commit: bool = False,
) -> RecordingSession:
    (tmp_path / "src").mkdir()
    fixtures = tmp_path / "fixtures"
    fixtures.mkdir()
    (fixtures / filename).write_text(
        json.dumps(
            entries
            if entries is not None
            else [
                {
                    "model": "{{cookiecutter.package_name}}.Widget",
                    "pk": 7,
                    "fields": {"name": "w"},
                }
            ]
        )
    )
    monkeypatch.setattr(
        loaddata_module, "settings", SimpleNamespace(BASE_DIR=tmp_path / "src")
    )
    created = RecordingSession(fail_commit=fail_commit)
    monkeypatch.setattr(loaddata_module, "session", lambda: created)
    monkeypatch.setattr(models_module, model_name, model, raising=False)
    return created


def test_loaddata_creates_models(cli_client, tmp_path, monkeypatch):
    created = setup_fixture(tmp_path, monkeypatch)

    result = cli_client.invoke(loaddata_module.cli, ["--files", "widgets.json"])

    assert result.exit_code == 0
    assert created.committed
    assert len(created.added) == 1
    assert created.added[0].fields == {"id": 7, "name": "w"}


def test_loaddata_maps_composite_primary_key(cli_client, tmp_path, monkeypatch):
    created = setup_fixture(
        tmp_path,
        monkeypatch,
        filename="composite.json",
        model=Composite,
        model_name="Composite",
        entries=[
            {
                "model": "{{cookiecutter.package_name}}.Composite",
                "pk": [3, 7],
                "fields": {"name": "w"},
            }
        ],
    )

    result = cli_client.invoke(loaddata_module.cli, ["--files", "composite.json"])

    assert result.exit_code == 0
    assert created.added[0].fields == {"id": 7, "name": "w", "tenant": 3}


def test_loaddata_leaves_null_pk_to_the_database(cli_client, tmp_path, monkeypatch):
    created = setup_fixture(
        tmp_path,
        monkeypatch,
        entries=[
            {
                "model": "{{cookiecutter.package_name}}.Widget",
                "pk": None,
                "fields": {"name": "w"},
            }
        ],
    )

    result = cli_client.invoke(loaddata_module.cli, ["--files", "widgets.json"])

    assert result.exit_code == 0
    obj = created.added[0]
    assert obj.fields == {"name": "w"}
    assert not hasattr(obj, "id")


def test_loaddata_rejects_non_table_models(cli_client, tmp_path, monkeypatch):
    setup_fixture(
        tmp_path,
        monkeypatch,
        filename="plain.json",
        model=Plain,
        model_name="Plain",
        entries=[
            {
                "model": "{{cookiecutter.package_name}}.Plain",
                "pk": 1,
                "fields": {"name": "w"},
            }
        ],
    )

    result = cli_client.invoke(loaddata_module.cli, ["--files", "plain.json"])

    assert result.exit_code == 1
    assert isinstance(result.exception, ValueError)


def test_loaddata_rolls_back_on_integrity_error(cli_client, tmp_path, monkeypatch):
    created = setup_fixture(tmp_path, monkeypatch, fail_commit=True)

    result = cli_client.invoke(loaddata_module.cli, ["--files", "widgets.json"])

    assert result.exit_code == 0
    assert created.rolled_back
