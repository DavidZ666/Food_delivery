# Central HTTP mapping for domain errors

Existing route modules repeat the mapping from service and repository errors to
HTTP status codes and response bodies. Adding more routes with the same mapping
would make it easier for equivalent failures to return different responses.

New application code can raise a `DomainError` subclass with a client-safe
message. The class supplies the HTTP status, and the FastAPI handler returns
`{"detail": "…"}`. Use `NotFoundError` (404), `ConflictError` (409),
`ForbiddenError` (403), or `UnprocessableError` (422). The base class defaults
to 500. `NotFoundError` remains catchable as `LookupError`. `ConflictError`
and `UnprocessableError` remain catchable as `ValueError`. `ForbiddenError`
inherits directly from `DomainError` so it stays distinct from storage errors
such as `PermissionError` and other `OSError` subclasses.

Keeping the mapping in each route would duplicate status and message handling.
Raising FastAPI's `HTTPException` from services would couple business rules to
the HTTP framework. Catching built-in exceptions centrally would risk exposing
unexpected failures as client errors. The handler catches only `DomainError`.
Unexpected exceptions follow FastAPI's default plain-text 500 path. Request
validation and authentication keep their existing handlers and HTTP responses.

The follow-up will migrate the existing routes one module at a time. A migrated
error must preserve its status, body, and headers in every route that catches it.
Keep explicit handling for route-specific responses and for the bearer challenge
in authentication. [Route migration issue](https://github.com/DavidZ666/Food_delivery/issues/163)

The regression tests load the production handler registrations into an isolated
FastAPI app and verify all domain statuses, JSON detail messages, compatibility
with existing catches, and the plain-text 500 for unexpected exceptions.
[Domain error tests](../../tests/test_domain_errors.py) ·
[API contract tests](../../tests/test_api_contract.py) ·
[FastAPI custom exception handlers](https://fastapi.tiangolo.com/tutorial/handling-errors/#install-custom-exception-handlers)
