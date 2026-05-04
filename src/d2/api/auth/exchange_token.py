from __future__ import annotations

import logging
import os
from typing import Any

import httpx
from fastapi import HTTPException, Request

from d2.api.session import InMemorySessionStore
from .login import consume_code_verifier

log = logging.getLogger(__name__)


async def handle_callback(request: Request, payload: dict[str, Any]) -> dict[str, bool]:
    """Exchange authorization code for tokens. Store tokens in memory (server-side).
    
    Validates PKCE state/verifier, exchanges code with Keycloak,
    stores tokens in in-memory session, sets session_id in cookie.

    Expects JSON body: { "code": "...", "state": "..." }
    
    Returns: {"success": true}
    """
    code = payload.get("code")
    state = payload.get("state")

    if not code or not state:
        raise HTTPException(status_code=400, detail="missing code or state")

    # Retrieve and validate PKCE verifier from cookie
    code_verifier = await consume_code_verifier(request, state)
    if not code_verifier:
        raise HTTPException(status_code=400, detail="missing or already-consumed code_verifier for state")

    token_url = (
        f"{os.getenv('KEYCLOAK_SERVER_URL', 'http://localhost:8080/')}realms/HealthCare/protocol/openid-connect/token"
    )

    client_id = os.getenv("KEYCLOAK_CLIENT_ID", "d2-client")
    client_secret = os.getenv("KEYCLOAK_CLIENT_SECRET", "")
    redirect_uri = os.getenv("KEYCLOAK_REDIRECT_URI", "http://localhost:3000/callback")

    data = {
        "grant_type": "authorization_code",
        "client_id": client_id,
        "client_secret": client_secret,
        "code": code,
        "redirect_uri": redirect_uri,
        "code_verifier": code_verifier,
    }

    async with httpx.AsyncClient() as client:
        resp = await client.post(token_url, data=data, headers={"Content-Type": "application/x-www-form-urlencoded"})

    if resp.status_code != 200:
        log.error("token exchange failed: %s", resp.text)
        raise HTTPException(status_code=400, detail=f"token exchange failed: {resp.text}")

    tokens = resp.json()
    if not tokens.get("access_token"):
        raise HTTPException(status_code=400, detail="token response missing access_token")

    # Extract identity (sub) — prefer from access_token claims, fallback to id_token
    # TODO: decode JWT to extract claims instead of relying on Keycloak response format
    sub = tokens.get("sub", "unknown")

    # Create session in memory and store only session_id in cookie
    session_data = {
        "access_token": tokens.get("access_token"),
        "refresh_token": tokens.get("refresh_token"),
        "id_token": tokens.get("id_token"),
        "sub": sub,
    }
    session_id = InMemorySessionStore.create_session(session_data)

    # Store session_id in encrypted cookie
    request.session["session_id"] = session_id
    
    # Clear PKCE state from cookie (no longer needed)
    request.session.pop("state", None)
    request.session.pop("code_verifier", None)

    log.debug(f"callback: session_id={session_id} created, tokens stored in memory, state={state}")

    return {"success": True}

