"""
FastAPI dependencies: settings, database sessions, auth/session helpers.

`get_db` yields one async SQLAlchemy session per request.
Auth is backed by the server-side session store populated during OIDC login.
"""

from __future__ import annotations

from typing import Annotated, AsyncIterator, Any

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from d2.api.session import InMemorySessionStore
from d2.config import Settings, get_settings
from d2.db.connection import get_session_maker


def get_config() -> Settings:
    return get_settings()


SettingsDep = Annotated[Settings, Depends(get_config)]


async def get_db() -> AsyncIterator[AsyncSession]:
    session_maker = get_session_maker()
    async with session_maker() as session:
        yield session


DbSession = Annotated[AsyncSession, Depends(get_db)]


def _unauthorized(detail: str = "authentication required") -> HTTPException:
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail)


async def get_current_session(request: Request) -> dict[str, Any]:
    """Return the active server-side session or raise 401.

    The browser only stores the opaque session_id in the signed cookie.
    All user identity and token data stays in the in-memory session store.
    """
    session_id = request.session.get("session_id")
    if not session_id:
        raise _unauthorized()

    session_data = InMemorySessionStore.get_session(session_id)
    if not session_data:
        request.session.pop("session_id", None)
        raise _unauthorized("session expired")

    return {"session_id": session_id, **session_data}


CurrentSession = Annotated[dict[str, Any], Depends(get_current_session)]


async def get_current_user(session: CurrentSession) -> dict[str, Any]:
    """Return the authenticated user context for request handlers."""
    return session


CurrentUser = Annotated[dict[str, Any], Depends(get_current_user)]


def require_roles(*allowed_roles: str):
    """Build a dependency that allows only users with the given roles."""

    normalized_roles = {role.lower() for role in allowed_roles}

    async def _role_guard(user: CurrentUser) -> dict[str, Any]:
        role = str(user.get("role") or "").lower()
        if normalized_roles and role not in normalized_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="insufficient permissions",
            )
        return user

    return Depends(_role_guard)
