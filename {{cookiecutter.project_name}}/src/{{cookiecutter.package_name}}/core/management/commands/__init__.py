from typer import Typer

from {{cookiecutter.package_name}}.core.management.commands import (
    loaddata,
    runserver,
    shell,
    startapp,
)

commands: list[Typer] = [loaddata.cli, runserver.cli, shell.cli, startapp.cli]

__all__ = ["commands"]
