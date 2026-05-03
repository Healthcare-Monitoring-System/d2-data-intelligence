from __future__ import annotations

import os
from typing import Any

import httpx
from fastapi import Body, HTTPException

from .login import get_session_entry, consume_code_verifier


async def handle_callback(payload: dict[str, Any] = Body(...)) -> dict[str, bool]:
    """Exchange authorization code for tokens and store them server-side.

    Expects JSON body: { "code": "...", "state": "..." }
    """
    code = payload.get("code")
    state = payload.get("state")
    if not code or not state:
        raise HTTPException(status_code=400, detail="missing code or state")

    entry = get_session_entry(state)
    if not entry:
        raise HTTPException(status_code=400, detail="invalid or expired state")

    # Consume the verifier to prevent replay.
    code_verifier = consume_code_verifier(state)
    if not code_verifier:
        raise HTTPException(status_code=400, detail="missing or already-consumed code_verifier for state")

    token_url = (
        "http://127.0.0.1:8080/realms/HealthCare/protocol/openid-connect/token"
    )

    client_id = os.getenv("KEYCLOAK_CLIENT_ID", "medicare")
    client_secret = os.getenv("KEYCLOAK_CLIENT_SECRET", "")
    redirect_uri = os.getenv("KEYCLOAK_REDIRECT_URI", "http://localhost:3000/callback")

    print("client_id:", client_id)
    print("client_secret:", client_secret)
    print("redirect_uri:", redirect_uri)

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
        raise HTTPException(status_code=400, detail={"token_error": resp.text})

    tokens = resp.json()
    # Expect access_token, refresh_token, id_token
    if not tokens.get("access_token"):
        raise HTTPException(status_code=400, detail="token response missing access_token")

    # Store tokens in the in-memory session entry
    entry["tokens"] = {
        "access_token": tokens.get("access_token"),
        "refresh_token": tokens.get("refresh_token"),
        "id_token": tokens.get("id_token"),
    }

    return {"success": True}
