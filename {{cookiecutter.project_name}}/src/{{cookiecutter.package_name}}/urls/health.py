from http import HTTPMethod, HTTPStatus

from fastapi import APIRouter

from {{cookiecutter.package_name}}.views import health

health_router: APIRouter = APIRouter(prefix="/health")
health_router.add_api_route("/", health, status_code=HTTPStatus.OK, methods=[HTTPMethod.GET])

__all__ = ["health_router"]
