"""
FastAPI dependencies: settings, database sessions, (future) auth.

`get_db` yields one async SQLAlchemy session per request. Auth is a stub until
D4 wires Keycloak — routes that need it should still `Depends(get_current_user)`
so the call site doesn't change later.
"""

from __future__ import annotations

from typing import Annotated, AsyncIterator

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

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


async def get_current_user() -> dict[str, str]:
    """Stub user — replace once D4 ships Keycloak. Routes already depend on this
    so wiring real JWT validation later won't change call sites."""
    # TODO (D4): validate bearer token against Keycloak JWKS, return real claims.
    return {"sub": "demo", "role": "doctor"}


CurrentUser = Annotated[dict, Depends(get_current_user)]
