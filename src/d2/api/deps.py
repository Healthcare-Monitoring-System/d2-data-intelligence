"""
FastAPI dependencies: database sessions, auth, settings.

TODO (API track + D4):
  - Implement oauth2_scheme = HTTPBearer(auto_error=False) and validate JWT against Keycloak.
  - Yield async DB session per request using d2.db.connection.get_engine().

Example (pseudocode only — implement with real JWKS client):

    async def get_current_user(token: str = Depends(oauth2_scheme)) -> UserClaims:
        if not token:
            raise HTTPException(401, "Missing bearer token")
        # decode + validate signature, issuer, audience
        return claims
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends

from d2.config import Settings, get_settings


def get_config() -> Settings:
    """Inject settings into routes."""
    return get_settings()


SettingsDep = Annotated[Settings, Depends(get_config)]
