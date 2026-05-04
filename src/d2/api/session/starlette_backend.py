"""Starlette session backend using encrypted cookies."""

import logging
from typing import Any, Dict

from fastapi import Request

from .base import SessionManager

log = logging.getLogger(__name__)


class StarletteSessionBackend(SessionManager):
    """Session manager using Starlette's SessionMiddleware (secure cookies).

    Requires SessionMiddleware to be added to FastAPI app.
    NOTE: Starlette detects session changes via the dict interface.
    """

    def __init__(self, request: Request):
        self.request = request

    async def get(self, key: str, default: Any = None) -> Any:
        """Retrieve a session value from request.session."""
        val = self.request.session.get(key, default)
        log.debug(f"session.get({key}) = {val is not None and '<redacted>' or 'None'}")
        return val

    async def set(self, key: str, value: Any) -> None:
        """Store a session value in request.session."""
        # Direct assignment to trigger Starlette's session change detection
        self.request.session[key] = value
        log.debug(f"session.set({key}) = <set>")

    async def delete(self, key: str) -> None:
        """Delete a session key."""
        self.request.session.pop(key, None)
        log.debug(f"session.delete({key})")

    async def get_all(self) -> Dict[str, Any]:
        """Retrieve entire session dict."""
        return dict(self.request.session)

    async def clear(self) -> None:
        """Clear all session data."""
        self.request.session.clear()
        log.debug("session.clear()")
