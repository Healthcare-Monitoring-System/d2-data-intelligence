from __future__ import annotations

import base64
import json
import logging
import os
from typing import Any

import httpx
from fastapi import HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from d2.api.session import InMemorySessionStore
from d2.db import repository
from .login import consume_code_verifier

log = logging.getLogger(__name__)


def _extract_sub_from_jwt(token: str | None) -> str | None:
    """Decode JWT payload without signature verification and return `sub` if present."""
    if not token or "." not in token:
        return None
    parts = token.split(".")
    if len(parts) < 2:
        return None
    payload = parts[1]
    padding = "=" * (-len(payload) % 4)
    try:
        raw = base64.urlsafe_b64decode(payload + padding)
        claims = json.loads(raw.decode("utf-8"))
    except (ValueError, json.JSONDecodeError):
        return None
    sub = claims.get("sub")
    return str(sub) if sub else None


def _extract_claims_from_jwt(token: str | None) -> dict[str, Any] | None:
    """Decode JWT payload without signature verification and return all claims."""
    if not token or "." not in token:
        return None
    parts = token.split(".")
    if len(parts) < 2:
        return None
    payload = parts[1]
    padding = "=" * (-len(payload) % 4)
    try:
        raw = base64.urlsafe_b64decode(payload + padding)
        claims = json.loads(raw.decode("utf-8"))
        print(f"_extract_claims_from_jwt: claims={claims}")
        return claims
    except (ValueError, json.JSONDecodeError):
        return None


async def handle_callback(request: Request, payload: dict[str, Any], db: AsyncSession) -> dict[str, Any]:
    """Exchange authorization code for tokens. Store tokens in memory (server-side).
    
    Validates PKCE state/verifier, exchanges code with Keycloak,
    stores tokens in in-memory session, sets session_id in cookie.

    Expects JSON body: { "code": "...", "state": "..." }
    
    Returns: {
        "success": true,
        "session_id": "...",
        "role": "patient" | "doctor" | "admin" | ...,
        "preferred_username": "...",
        "name": "...",
        "email": "..."
    }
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

    # Extract identity subject and role from JWT claims.
    id_token = tokens.get("id_token")
    access_token = tokens.get("access_token")
    
    sub = _extract_sub_from_jwt(id_token) or _extract_sub_from_jwt(access_token)
    if not sub:
        raise HTTPException(status_code=400, detail="token response missing subject (sub)")
    
    # Extract role and email from claims (try id_token first, then access_token).
    id_claims = _extract_claims_from_jwt(id_token) or {}
    access_claims = _extract_claims_from_jwt(access_token) or {}
    
    # Merge claims with preference for id_token
    claims = {**access_claims, **id_claims}
    
    role = claims.get("realm_access", {}).get("roles", []) or claims.get("roles", [])
    if isinstance(role, list):
        role = role[0] if role else None
    role = str(role).lower() if role else None
    
    email = claims.get("email")
    preferred_username = claims.get("preferred_username")
    given_name = claims.get("given_name")
    family_name = claims.get("family_name")
    name = claims.get("name")
    
    log.debug(f"callback: sub={sub}, role={role}, email={email}, preferred_username={preferred_username}")
    
    # Persist auth_subject to DB and get its id.
    auth_subject_id = await repository.upsert_auth_subject(db, sub)
    
    # Link auth_subject to doctor or patient based on role.
    if role and ("doctor" in role or "medical" in role or "admin" in role):
        # Link to doctor if email exists
        if email:
            try:
                link_result = await repository.link_auth_subject_to_doctor(db, auth_subject_id, email)
                if link_result:
                    log.debug(f"callback: linked auth_subject_id={auth_subject_id} to doctor_id={link_result}")
                else:
                    log.warning(f"callback: no doctor found with email={email} for role={role}")
            except Exception as e:
                log.error(f"callback: failed to link auth_subject to doctor: {e}")
    elif role and "patient" in role:
        # For patients, we typically need to link by patient_id (from claims or later in session)
        # For now, we just store the auth_subject and log it
        log.debug(f"callback: auth_subject_id={auth_subject_id} marked as patient (role={role})")

    # Create session in memory and store only session_id in cookie
    session_data = {
        "access_token": access_token,
        "refresh_token": tokens.get("refresh_token"),
        "id_token": id_token,
        "sub": sub,
        "role": role,
        "email": email,
        "preferred_username": preferred_username,
        "given_name": given_name,
        "family_name": family_name,
        "name": name,
        "auth_subject_id": auth_subject_id,
    }
    session_id = InMemorySessionStore.create_session(session_data)

    # Store session_id in encrypted cookie
    request.session["session_id"] = session_id
    
    # Clear PKCE state from cookie (no longer needed)
    request.session.pop("state", None)
    request.session.pop("code_verifier", None)

    log.debug(f"callback: session_id={session_id} created, tokens stored in memory, state={state}")

    # Return session details to frontend for UI use
    return {
        "success": True,
        "session_id": session_id,
        "role": role,
        "preferred_username": preferred_username,
        "name": name,
        "email": email,
    }

