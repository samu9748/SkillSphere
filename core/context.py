"""Request-scoped context (current request / request id) using contextvars."""
from contextvars import ContextVar

_current_request = ContextVar("current_request", default=None)
_request_id = ContextVar("request_id", default="-")


def set_current_request(request, request_id="-"):
    return _current_request.set(request), _request_id.set(request_id)


def reset_current_request(tokens):
    _current_request.reset(tokens[0])
    _request_id.reset(tokens[1])


def get_current_request():
    return _current_request.get()


def get_request_id():
    return _request_id.get()


def get_current_user():
    request = get_current_request()
    user = getattr(request, "user", None)
    if user is not None and getattr(user, "is_authenticated", False):
        return user
    return None
