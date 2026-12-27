import importlib.util
import types
from pathlib import Path

import pytest

from {{cookiecutter.package_name}}.core.management.commands import (
    startapp as startapp_module,
)
from {{cookiecutter.package_name}}.core.management.commands.startapp import (
    StartappError,
    create_app,
)

SHARED_PATHS = [
    "__init__.py",
    "management/__init__.py",
    "management/commands/__init__.py",
    "services/__init__.py",
    "entities/__init__.py",
    "utils/__init__.py",
]

VERSION_PATHS = [
    "__init__.py",
    "schemas/__init__.py",
    "schemas/domain/__init__.py",
    "views/__init__.py",
    "urls/__init__.py",
]


def load_module(path: Path, name: str) -> types.ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_package_root_points_at_project_package():
    root = startapp_module.package_root()

    assert root.name == "{{cookiecutter.package_name}}"
    assert (root / "__init__.py").is_file()


def test_startapp_creates_full_tree(tmp_path):
    result = create_app(tmp_path, "blog", 1)

    assert result.created_shared is True
    assert result.version_dir == tmp_path / "apps" / "blog" / "v1"
    assert (tmp_path / "apps" / "__init__.py").is_file()
    for relative_path in SHARED_PATHS + [f"v1/{path}" for path in VERSION_PATHS]:
        assert (tmp_path / "apps" / "blog" / relative_path).is_file()

    management_init = (
        tmp_path / "apps" / "blog" / "management" / "__init__.py"
    ).read_text()
    assert 'name="blog"' in management_init
    assert "{{cookiecutter.package_name}}.apps.blog.management.commands" in management_init

    commands = (
        tmp_path / "apps" / "blog" / "management" / "commands" / "__init__.py"
    ).read_text()
    assert "commands: list[Typer] = []" in commands

    urls = (tmp_path / "apps" / "blog" / "v1" / "urls" / "__init__.py").read_text()
    assert 'APIRouter(prefix="/blog"' in urls
    assert 'tags=["blog"]' in urls
    assert "blog_router" in urls


def test_startapp_defaults_to_v1(cli_client, tmp_path, monkeypatch):
    monkeypatch.setattr(startapp_module, "package_root", lambda: tmp_path)

    result = cli_client.invoke(startapp_module.cli, ["blog"])

    assert result.exit_code == 0
    assert (tmp_path / "apps" / "blog" / "v1" / "urls" / "__init__.py").is_file()
    assert "Manual next steps:" in result.output
    assert "{{cookiecutter.package_name}}/urls/api/v1/__init__.py" in result.output
    assert "{{cookiecutter.package_name}}/core/management/commands/__init__.py" in result.output


def test_startapp_accepts_api_version_option(cli_client, tmp_path, monkeypatch):
    monkeypatch.setattr(startapp_module, "package_root", lambda: tmp_path)

    result = cli_client.invoke(startapp_module.cli, ["blog", "-V", "2"])

    assert result.exit_code == 0
    assert (tmp_path / "apps" / "blog" / "v2" / "urls" / "__init__.py").is_file()
    assert not (tmp_path / "apps" / "blog" / "v1").exists()
    assert "{{cookiecutter.package_name}}/urls/api/v2/__init__.py" in result.output


def test_startapp_adds_new_version_to_existing_app(tmp_path):
    create_app(tmp_path, "blog", 1)
    sentinel = tmp_path / "apps" / "blog" / "services" / "__init__.py"
    sentinel.write_text("# sentinel\n")

    result = create_app(tmp_path, "blog", 2)

    assert result.created_shared is False
    assert sentinel.read_text() == "# sentinel\n"
    assert (tmp_path / "apps" / "blog" / "v1").is_dir()
    assert (tmp_path / "apps" / "blog" / "v2" / "urls" / "__init__.py").is_file()


def test_startapp_rejects_existing_version(tmp_path):
    create_app(tmp_path, "blog", 1)

    with pytest.raises(StartappError, match="already exists"):
        create_app(tmp_path, "blog", 1)


def test_startapp_cli_reports_existing_version(cli_client, tmp_path, monkeypatch):
    create_app(tmp_path, "blog", 1)
    monkeypatch.setattr(startapp_module, "package_root", lambda: tmp_path)

    result = cli_client.invoke(startapp_module.cli, ["blog"])

    assert result.exit_code == 1
    assert "already exists" in result.stderr


@pytest.mark.parametrize("name", ["Blog", "blog-app", "1blog", "_blog", ""])
def test_startapp_rejects_invalid_name(tmp_path, name):
    with pytest.raises(StartappError, match="Invalid app name"):
        create_app(tmp_path, name, 1)


@pytest.mark.parametrize("name", ["class", "apps", "core", "models", "views"])
def test_startapp_rejects_keyword_and_reserved_name(tmp_path, name):
    with pytest.raises(StartappError, match="Invalid app name"):
        create_app(tmp_path, name, 1)


@pytest.mark.parametrize("api_version", [0, -1])
def test_startapp_rejects_invalid_api_version(tmp_path, api_version):
    with pytest.raises(StartappError, match="positive integer"):
        create_app(tmp_path, "blog", api_version)


def test_startapp_rejects_non_package_app_directory(tmp_path):
    (tmp_path / "apps" / "blog").mkdir(parents=True)

    with pytest.raises(StartappError, match="not a startapp package"):
        create_app(tmp_path, "blog", 1)


def test_startapp_rejects_apps_that_is_a_file(tmp_path):
    (tmp_path / "apps").write_text("")

    with pytest.raises(StartappError, match="not a directory"):
        create_app(tmp_path, "blog", 1)


def test_startapp_preserves_existing_apps_init(tmp_path):
    (tmp_path / "apps").mkdir()
    apps_init = tmp_path / "apps" / "__init__.py"
    apps_init.write_text("# keep\n")

    create_app(tmp_path, "blog", 1)

    assert apps_init.read_text() == "# keep\n"


def test_startapp_generated_stubs_are_importable(tmp_path):
    create_app(tmp_path, "blog", 1)

    commands = load_module(
        tmp_path / "apps" / "blog" / "management" / "commands" / "__init__.py",
        "generated_blog_commands",
    )
    urls = load_module(
        tmp_path / "apps" / "blog" / "v1" / "urls" / "__init__.py",
        "generated_blog_urls",
    )

    assert commands.commands == []
    assert urls.blog_router.prefix == "/blog"
