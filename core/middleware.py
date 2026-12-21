"""Request context + request logging + exception logging middleware."""
import logging
import time
import uuid

from .context import reset_current_request, set_current_request

logger = logging.getLogger("skillsphere.request")


class RequestContextMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
        request.request_id = request_id
        tokens = set_current_request(request, request_id)
        start = time.monotonic()
        response = None
        try:
            response = self.get_response(request)
        finally:
            duration = round((time.monotonic() - start) * 1000, 2)
            user = getattr(request, "user", None)
            user_id = user.pk if getattr(user, "is_authenticated", False) else None
            status = getattr(response, "status_code", 500)
            logger.info(
                "request",
                extra={
                    "method": request.method,
                    "path": request.get_full_path(),
                    "status": status,
                    "duration_ms": duration,
                    "user_id": user_id,
                },
            )
            reset_current_request(tokens)
        response["X-Request-ID"] = request_id
        return response

    def process_exception(self, request, exception):
        logger.error(
            "unhandled exception: %s", exception.__class__.__name__,
            exc_info=exception,
            extra={"method": request.method, "path": request.get_full_path()},
        )
        return None
