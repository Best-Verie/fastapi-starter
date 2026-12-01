from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field

from app.core.errors import ConflictError
from app.main import create_app


class Payload(BaseModel):
    title: str = Field(min_length=3)


@pytest.fixture
def app_with_test_routes() -> FastAPI:
    app = create_app()

    @app.get("/_test/conflict")
    def conflict() -> None:
        raise ConflictError("Already exists.", field_errors={"title": "Taken."})

    @app.post("/_test/validate")
    def validate(payload: Payload) -> Payload:
        return payload

    @app.get("/_test/crash")
    def crash() -> None:
        raise RuntimeError("secret internal detail")

    return app


@pytest.fixture
def test_client(app_with_test_routes: FastAPI) -> Iterator[TestClient]:
    with TestClient(app_with_test_routes, raise_server_exceptions=False) as client:
        yield client


def test_app_error_uses_standard_shape(test_client: TestClient) -> None:
    response = test_client.get("/_test/conflict")

    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "conflict"
    assert error["fieldErrors"] == {"title": "Taken."}
    assert error["requestId"] == response.headers["X-Request-ID"]


def test_validation_errors_are_mapped_to_fields(test_client: TestClient) -> None:
    response = test_client.post("/_test/validate", json={"title": "ab"})

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert "title" in error["fieldErrors"]


def test_unknown_route_returns_standard_404(test_client: TestClient) -> None:
    response = test_client.get("/does-not-exist")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_unexpected_error_hides_details(test_client: TestClient) -> None:
    response = test_client.get("/_test/crash")

    assert response.status_code == 500
    error = response.json()["error"]
    assert error["code"] == "internal_error"
    assert "secret" not in response.text
    assert error["requestId"]


def test_safe_incoming_request_id_is_echoed(test_client: TestClient) -> None:
    response = test_client.get("/health", headers={"X-Request-ID": "abc-123"})

    assert response.headers["X-Request-ID"] == "abc-123"


def test_unsafe_incoming_request_id_is_replaced(test_client: TestClient) -> None:
    response = test_client.get("/health", headers={"X-Request-ID": "bad id\nwith newline"})

    assert response.headers["X-Request-ID"] != "bad id\nwith newline"
