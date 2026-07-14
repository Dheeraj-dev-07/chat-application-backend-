"""Middleware to attach a unique request ID to each incoming request.

The request ID is stored on ``request.state.request_id`` so that any downstream
code (handlers, exception handlers, logger) can access it.  It is also added to
the ``X-Request-ID`` response header for client correlation.
"""

import uuid
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response


class RequestIDMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        # Generate a UUID4 for the request
        request_id = str(uuid.uuid4())
        request.state.request_id = request_id
        response: Response = await call_next(request)
        # Expose the ID in response headers for tracing on the client side
        response.headers["X-Request-ID"] = request_id
        return response
