from __future__ import annotations

from urllib.parse import urlencode

import base64
import hashlib
import os
import secrets
import logging

from fastapi import Request
from fastapi.responses import RedirectResponse

from d2.api.session import InMemorySessionStore

log = logging.getLogger(__name__)


def generate_state() -> str:
    return secrets.token_urlsafe(32)


def generate_code_verifier() -> str:
    # PKCE code_verifier must be between 43 and 128 characters. token_urlsafe(64)
    # yields ~86 characters which is within the spec.
    return secrets.token_urlsafe(64)


def code_challenge_s256(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    # base64 urlsafe without padding
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


async def start_login(request: Request) -> dict[str, str]:
    """Start OIDC authorization with PKCE.
    
    Stores state + code_verifier in encrypted cookie. Returns Keycloak auth URL.
    
    Environment variables (optional): 
    - KEYCLOAK_CLIENT_ID: defaults to "d2-client"
    - KEYCLOAK_REDIRECT_URI: defaults to "http://localhost:3000/callback"
    - KEYCLOAK_SERVER_URL: defaults to "http://localhost:8080/"
    
    Returns: 
        {"status": "ok", "url": "<keycloak_auth_endpoint_with_params>"}
    """
    log.debug("Initiating login flow")

    client_id = os.getenv("KEYCLOAK_CLIENT_ID", "d2-client")
    redirect_uri = os.getenv("KEYCLOAK_REDIRECT_URI", "http://localhost:3000/callback")
    keycloak_auth_endpoint = (
        f"{os.getenv('KEYCLOAK_SERVER_URL', 'http://localhost:8080/')}realms/HealthCare/protocol/openid-connect/auth"
    )

    # Generate PKCE parameters
    state = generate_state()
    code_verifier = generate_code_verifier()
    code_challenge = code_challenge_s256(code_verifier)

    # Store PKCE state in encrypted cookie (not in memory — state is transient)
    request.session["state"] = state
    request.session["code_verifier"] = code_verifier

    params = {
        "client_id": client_id,
        "response_type": "code",
        "scope": "openid",
        "redirect_uri": redirect_uri,
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
        # "prompt": "login",  # Force login screen for demo; remove in production for SSO
    }

    log.debug(
        "login_start: state=%s code_challenge=%s client_id=%s redirect_uri=%s",
        state,
        code_challenge,
        client_id,
        redirect_uri,
    )

    url = f"{keycloak_auth_endpoint}?{urlencode(params)}"
    return RedirectResponse(url=url)



async def consume_code_verifier(request: Request, stored_state: str) -> str | None:
    """Retrieve and verify code_verifier from cookie.
    
    Validates that the state matches; returns the verifier (will be deleted
    after successful token exchange in exchange_token.py).
    
    Args:
        request: FastAPI request (cookie access)
        stored_state: The state value from Keycloak callback
        
    Returns:
        code_verifier if state matches, None otherwise (CSRF attack or expired)
    """
    session_state = request.session.get("state")
    code_verifier = request.session.get("code_verifier")
    
    log.debug(f"consume_code_verifier: session_state={session_state}, stored_state={stored_state}")

    if session_state != stored_state:
        log.warning(f"State mismatch: expected={stored_state}, got={session_state} (CSRF?)")
        return None  # CSRF attempt or expired session
    
    if not code_verifier:
        log.warning(f"code_verifier missing for state={stored_state}")
        return None
    
    return code_verifier


async def logout(request: Request) -> dict[str, str]:
    """Log out the user: clear session and return Keycloak logout URL.
    
    Retrieves id_token from memory (via session_id), clears session/memory,
    and returns Keycloak logout endpoint with id_token_hint.
    
    Returns:
        {"status": "ok", "url": "<keycloak_logout_url_with_params>"}
    """
    # Retrieve session_id from cookie
    session_id = request.session.get("session_id")
    log.debug(f"logout: session_id={session_id}")
    
    # Retrieve tokens from in-memory store via session_id
    id_token = None
    if session_id:
        session_data = InMemorySessionStore.get_session(session_id)
        if session_data:
            id_token = session_data.get("id_token")
            log.debug(f"logout: retrieved id_token for session_id={session_id}")
        # Delete the session from memory
        InMemorySessionStore.delete_session(session_id)
    
    # Clear cookie
    request.session.clear()

    keycloak_logout = (
        f"{os.getenv('KEYCLOAK_SERVER_URL', 'http://localhost:8080/')}realms/HealthCare/protocol/openid-connect/logout"
    )
    post_logout_redirect = os.getenv("POST_LOGOUT_REDIRECT_URI", "http://localhost:3000/")

    params = {"post_logout_redirect_uri": post_logout_redirect}
    if id_token:
        params["id_token_hint"] = id_token

    url = f"{keycloak_logout}?{urlencode(params)}"
    log.debug(f"logout: redirecting to {keycloak_logout}")
    return {"status": "ok", "url": url}