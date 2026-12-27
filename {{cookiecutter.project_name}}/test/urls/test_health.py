from fastapi.routing import APIRoute

from {{cookiecutter.package_name}}.urls.health import health_router
from {{cookiecutter.package_name}}.views import health


def test_health_route_is_registered():
    routes = [route for route in health_router.routes if isinstance(route, APIRoute)]
    assert len(routes) == 1
    route = routes[0]

    assert route.path == "/health/"
    assert route.methods == {"GET"}
    assert route.endpoint is health
