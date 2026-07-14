"""FastAPI global error handlers.

All handlers return a response that matches the standard error shape:

```json
{
  "success": false,
  "error": {
    "code": "...",
    "message": "...",
    "status_code": 500,
    "details": null,
    "request_id": "...",
    "timestamp": "2026-07-14T10:00:00Z"
  }
}
```
"""

import traceback
import uuid
from datetime import datetime
from fastapi import Request, HTTPException
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError

from .exceptions import (
    AppException,
    ValidationException,
    InternalServerException,
)
from .logging_config import logger


def _error_payload(request: Request, *, code: str, message: str, status_code: int, details=None):
    """Build the standard error payload.
    """
    request_id = getattr(request.state, "request_id", str(uuid.uuid4()))
    return {
        "success": False,
        "error": {
            "code": code,
            "message": message,
            "status_code": status_code,
            "details": details,
            "request_id": request_id,
            "timestamp": datetime.utcnow().isoformat() + "Z",
        },
    }


# ---------- Handler for our custom AppException hierarchy ----------
async def app_exception_handler(request: Request, exc: AppException):
    payload = _error_payload(
        request,
        code=exc.code,
        message=exc.message,
        status_code=exc.status_code,
        details=exc.details,
    )
    logger.error(
        "AppException",
        extra={
            "request_id": getattr(request.state, "request_id", None),
            "path": request.url.path,
            "method": request.method,
            "status_code": exc.status_code,
            "error_code": exc.code,
        },
    )
    return JSONResponse(status_code=exc.status_code, content=payload)


# ---------- Handler for FastAPI validation errors (Pydantic) ----------
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    # Transform FastAPI's errors list into a more readable details structure
    details = [{"loc": err["loc"], "msg": err["msg"], "type": err["type"]} for err in exc.errors()]
    payload = _error_payload(
        request,
        code="VALIDATION_ERROR",
        message="Request validation failed",
        status_code=422,
        details=details,
    )
    logger.warning(
        "ValidationError",
        extra={
            "request_id": getattr(request.state, "request_id", None),
            "path": request.url.path,
            "method": request.method,
            "details": details,
        },
    )
    return JSONResponse(status_code=422, content=payload)


# ---------- Handler for generic HTTPException ----------
async def http_exception_handler(request: Request, exc: HTTPException):
    payload = _error_payload(
        request,
        code="HTTP_EXCEPTION",
        message=exc.detail if isinstance(exc.detail, str) else "HTTP error",
        status_code=exc.status_code,
        details=None,
    )
    logger.error(
        "HTTPException",
        extra={
            "request_id": getattr(request.state, "request_id", None),
            "path": request.url.path,
            "method": request.method,
            "status_code": exc.status_code,
        },
    )
    return JSONResponse(status_code=exc.status_code, content=payload)


# ---------- Catch‑all handler for unexpected exceptions ----------
async def generic_exception_handler(request: Request, exc: Exception):
    # Log full traceback for server errors
    tb = traceback.format_exc()
    logger.error(
        "UnhandledException",
        extra={
            "request_id": getattr(request.state, "request_id", None),
            "path": request.url.path,
            "method": request.method,
            "traceback": tb,
        },
    )
    # Respond with a generic 500 error – never expose internal details
    payload = _error_payload(
        request,
        code="INTERNAL_SERVER_ERROR",
        message="Internal server error",
        status_code=500,
        details=None,
    )
    return JSONResponse(status_code=500, content=payload)


def register_error_handlers(app):
    """Utility to register all handlers on a FastAPI instance.
    """
    app.add_exception_handler(AppException, app_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(HTTPException, http_exception_handler)
    app.add_exception_handler(Exception, generic_exception_handler)
