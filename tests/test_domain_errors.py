import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient

from app.core.errors import (
    ConflictError,
    DomainError,
    ForbiddenError,
    NotFoundError,
    UnprocessableError,
)
from app.main import app


def request_with_error(error: Exception):
    test_app = FastAPI(exception_handlers=app.exception_handlers)
    router = APIRouter()

    @router.get("/error")
    def raise_error():
        raise error

    test_app.include_router(router)
    with TestClient(test_app, raise_server_exceptions=False) as client:
        return client.get("/error")


@pytest.mark.parametrize(
    ("error_type", "status_code"),
    [
        (DomainError, 500),
        (NotFoundError, 404),
        (ConflictError, 409),
        (ForbiddenError, 403),
        (UnprocessableError, 422),
    ],
)
def test_domain_errors_return_json_detail(error_type, status_code):
    detail = "This order isn’t available."
    response = request_with_error(error_type(detail))

    assert response.status_code == status_code
    assert response.headers["content-type"] == "application/json"
    assert response.json() == {"detail": detail}


@pytest.mark.parametrize(
    ("error_type", "compatible_type"),
    [(NotFoundError, LookupError), (ConflictError, ValueError), (UnprocessableError, ValueError)],
)
def test_legacy_exception_catches_keep_the_detail(error_type, compatible_type):
    with pytest.raises(compatible_type, match="Order error"):
        raise error_type("Order error")


def test_forbidden_error_is_distinct_from_os_errors():
    assert not issubclass(ForbiddenError, OSError)


@pytest.mark.parametrize("error_type", [RuntimeError, LookupError, ValueError, PermissionError])
def test_non_domain_errors_return_plain_text_500(error_type):
    response = request_with_error(error_type("Internal details"))

    assert response.status_code == 500
    assert response.headers["content-type"] == "text/plain; charset=utf-8"
    assert response.text == "Internal Server Error"
