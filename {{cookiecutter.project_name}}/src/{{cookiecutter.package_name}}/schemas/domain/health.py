from {{cookiecutter.package_name}}.schemas.base import Schema


class HealthQuery(Schema):
    """Query: Version"""

    throw: bool = False


class HealthResponse(Schema):
    """Reply: Version"""

    reply: str
