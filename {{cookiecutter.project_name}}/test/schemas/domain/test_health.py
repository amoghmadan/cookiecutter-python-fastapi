from {{cookiecutter.package_name}}.schemas.domain import HealthQuery, HealthResponse


def test_health_query_defaults_to_no_throw():
    payload = HealthQuery()
    assert payload.throw is False
    assert payload.model_dump() == {"throw": False}


def test_health_query_throw_flag():
    payload = HealthQuery(throw=True)
    assert payload.throw is True
    assert payload.model_dump() == {"throw": True}


def test_health_response_schema():
    payload = HealthResponse(reply="Pong")
    assert payload.reply == "Pong"
    assert payload.model_dump() == {"reply": "Pong"}
