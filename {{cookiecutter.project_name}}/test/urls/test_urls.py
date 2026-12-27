from {{cookiecutter.package_name}}.urls import urlpatterns
from {{cookiecutter.package_name}}.urls.api import api
from {{cookiecutter.package_name}}.urls.health import health_router


def test_root_urls_include_api_and_health():
    assert urlpatterns == [api, health_router]
