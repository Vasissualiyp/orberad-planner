"""What the route handlers share: reading a request and turning failures into answers."""

from __future__ import annotations

import functools
from collections.abc import Callable, Collection
from typing import Any

from agentctl_core.web.http import HttpError

from .. import runtime
from ..sources import registry
from ..sources.base import SourceError

_STATUS = {
    "not_configured": (409, "not_configured"),
    "unsupported": (409, "unsupported"),
    "usage": (400, "bad_request"),
    "not_found": (404, "not_found"),
    "lock": (409, "stale"),
    "forbidden": (403, "forbidden"),
    "upstream": (502, "upstream"),
    "unavailable": (503, "unavailable"),
}
_TEXTS = {
    "not_configured": "no source is connected",
    "unsupported": "the source does not offer this",
    "lock": "changed elsewhere",
    "upstream": "your assistant did not answer",
    "unavailable": "your assistant cannot be reached",
}


def rt() -> Any:
    return runtime.current()


def ask(req: Any, name: str, *, default: Any = None, kind: Callable[[str], Any] = str) -> Any:
    """One query parameter; a value of the wrong form is a 400."""
    value = req.arg(name)
    if value is None or value == "":
        return default
    if kind is bool:
        if value not in ("0", "1", "false", "true"):
            raise HttpError(400, "bad_request", f"{name}: 0 or 1")
        return value in ("1", "true")
    try:
        return kind(value)
    except ValueError:
        raise HttpError(400, "bad_request", f"{name}: not a valid value") from None


def body(req: Any, allowed: Collection[str], required: Collection[str] = ()) -> dict:
    """The JSON object of the request, without "via"."""
    found = req.json
    if not isinstance(found, dict):
        raise HttpError(400, "bad_request", "the body must be a JSON object")
    found = {key: value for key, value in found.items() if key != "via"}
    for key in found:
        if key not in allowed:
            raise HttpError(400, "bad_request", f"unexpected field: {key}")
    for key in required:
        if key not in found:
            raise HttpError(400, "bad_request", f"{key}: required")
    return found


def not_configured(kind: str, status: dict | None = None) -> dict:
    hint = (status or {}).get(kind, {}).get("hint") or registry.hint(kind)
    return {"configured": False, "hint": hint}


def http_error(error: SourceError) -> HttpError:
    status, code = _STATUS[error.kind]
    message = error.message or _TEXTS.get(error.kind, error.kind)
    extra: dict[str, Any] = {}
    if error.kind == "lock":
        extra = {"current_rev": error.current_rev, "retry_after": error.retry_after}
    return HttpError(status, code, message, **extra)


def guard(kind: str) -> Callable:
    """For a handler that reads or writes the source of `kind` ("tasks" or "calendar")."""

    def wrap(fn: Callable) -> Callable:
        @functools.wraps(fn)
        def handler(req: Any) -> Any:
            try:
                return fn(req)
            except ValueError as error:
                raise HttpError(400, "bad_request", str(error)) from None
            except SourceError as error:
                if error.kind == "not_configured" and req.method == "GET":
                    return not_configured(kind)
                raise http_error(error) from None

        return handler

    return wrap
