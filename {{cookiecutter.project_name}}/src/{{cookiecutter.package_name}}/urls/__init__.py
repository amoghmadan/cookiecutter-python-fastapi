from fastapi import APIRouter

from {{cookiecutter.package_name}}.urls.api import api
from {{cookiecutter.package_name}}.urls.health import health_router

urlpatterns: list[APIRouter] = [api, health_router]

__all__ = ["urlpatterns"]
