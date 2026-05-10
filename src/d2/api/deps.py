from __future__ import annotations

from typing import Annotated, AsyncIterator

from fastapi import Depends, HTTPException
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


def require_roles(*allowed_roles: str):
    """FastAPI dependency factory — returns a Depends() that enforces role access.

    Usage:
        @router.get("/path", dependencies=[Depends(require_roles("doctor", "admin"))])
        async def handler(user: dict = Depends(require_roles("doctor", "admin"))):
            ...

    While get_current_user is a stub, all roles pass. Once D4 wires real JWT
    validation, this will enforce actual Keycloak roles without changing call sites.
    """
    async def _check(user: dict = Depends(get_current_user)) -> dict:
        role = str(user.get("role") or "").lower()
        if allowed_roles and role not in [r.lower() for r in allowed_roles]:
            raise HTTPException(
                status_code=403,
                detail=f"Role '{role}' is not permitted. Required: {list(allowed_roles)}",
            )
        return user

    return Depends(_check)
