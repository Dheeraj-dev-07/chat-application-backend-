"""Application specific exception hierarchy.

All custom exceptions inherit from :class:`AppException` which stores a stable error
code, a human readable message, an HTTP status code and optional ``details``
that can be any JSON‑serialisable object.  Sub‑classes provide sensible defaults
so they can be raised with only a custom message or details when required.
"""

from typing import Any, Optional


class AppException(Exception):
    """Base class for all application errors.

    Attributes
    ----------
    code: str
        Machine‑readable identifier, e.g. ``USER_NOT_FOUND``.
    message: str
        Human readable description safe for end‑users.
    status_code: int
        HTTP status that will be returned.
    details: Optional[Any]
        Extra context – often a dict or list – for validation errors etc.
    """

    def __init__(self, *, code: str, message: str, status_code: int, details: Optional[Any] = None) -> None:
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details
        super().__init__(message)


class NotFoundException(AppException):
    def __init__(self, *, message: str = "Resource not found", details: Optional[Any] = None) -> None:
        super().__init__(code="NOT_FOUND", message=message, status_code=404, details=details)


class ValidationException(AppException):
    def __init__(self, *, message: str = "Validation error", details: Optional[Any] = None) -> None:
        super().__init__(code="VALIDATION_ERROR", message=message, status_code=422, details=details)


class UnauthorizedException(AppException):
    def __init__(self, *, message: str = "Unauthorized", details: Optional[Any] = None) -> None:
        super().__init__(code="UNAUTHORIZED", message=message, status_code=401, details=details)


class ForbiddenException(AppException):
    def __init__(self, *, message: str = "Forbidden", details: Optional[Any] = None) -> None:
        super().__init__(code="FORBIDDEN", message=message, status_code=403, details=details)


class ConflictException(AppException):
    def __init__(self, *, message: str = "Conflict", details: Optional[Any] = None) -> None:
        super().__init__(code="CONFLICT", message=message, status_code=409, details=details)


class RateLimitException(AppException):
    def __init__(self, *, message: str = "Too many requests", details: Optional[Any] = None) -> None:
        super().__init__(code="RATE_LIMIT_EXCEEDED", message=message, status_code=429, details=details)


class InternalServerException(AppException):
    def __init__(self, *, message: str = "Internal server error", details: Optional[Any] = None) -> None:
        super().__init__(code="INTERNAL_SERVER_ERROR", message=message, status_code=500, details=details)
