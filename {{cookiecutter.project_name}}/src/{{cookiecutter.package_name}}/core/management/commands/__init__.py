from typer import Typer

from {{cookiecutter.package_name}}.core.management.commands import (
    dumpdata,
    loaddata,
    runserver,
    shell,
    startapp,
)

commands: list[Typer] = [
    dumpdata.cli,
    loaddata.cli,
    runserver.cli,
    shell.cli,
    startapp.cli,
]

__all__ = ["commands"]
