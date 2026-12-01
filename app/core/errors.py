class DomainError(Exception):
    """An application error with a detail message safe to return to clients."""

    status_code = 500

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class NotFoundError(DomainError, LookupError):
    status_code = 404


class ConflictError(DomainError, ValueError):
    status_code = 409


class ForbiddenError(DomainError):
    status_code = 403


class UnprocessableError(DomainError, ValueError):
    status_code = 422
