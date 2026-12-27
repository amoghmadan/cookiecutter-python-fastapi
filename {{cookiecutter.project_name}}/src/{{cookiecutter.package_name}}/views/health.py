from typing import Annotated

from fastapi import Query
from sqlalchemy import Result, TextClause, text

from {{cookiecutter.package_name}}.__version__ import __version__
from {{cookiecutter.package_name}}.core.exceptions import Error
from {{cookiecutter.package_name}}.dependencies import DBSes
from {{cookiecutter.package_name}}.schemas.domain import HealthQuery, HealthResponse


async def health(
    query_params: Annotated[HealthQuery, Query()], db: DBSes
) -> HealthResponse:
    """Reply, Version"""
    if query_params.throw:
        raise Error("Raising custom exception for testing.")

    statement: TextClause = text("SELECT CAST(:version AS TEXT) AS version;")
    result: Result = await db.execute(statement, {"version": __version__})
    string: str = result.scalar_one()
    return HealthResponse(reply=string)
