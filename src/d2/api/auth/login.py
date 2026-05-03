from __future__ import annotations

from typing import Dict
from urllib.parse import urlencode

import base64
import hashlib
import os
import secrets
import time

import logging
from fastapi import Request
from starlette.responses import RedirectResponse

log = logging.getLogger(__name__)

# Simple in-memory server-side session store for PKCE challenges.
# Maps state -> {code_verifier, created}
_SERVER_SESSIONS: Dict[str, Dict[str, object]] = {}
_SESSION_TTL = 600  # seconds


def _cleanup_sessions() -> None:
    """Remove expired sessions (best-effort, called on each /login)."""
    now = time.time()
    expired = [k for k, v in _SERVER_SESSIONS.items() if now - float(v.get("created", 0)) > _SESSION_TTL]
    for k in expired:
        _SERVER_SESSIONS.pop(k, None)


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


async def start_login(request: Request) -> RedirectResponse:
    """Start OIDC authorization with PKCE and store state + code_verifier server-side.

    Environment variables (optional): KEYCLOAK_CLIENT_ID, KEYCLOAK_REDIRECT_URI
    """
    log.debug("Initiating login flow")
    _cleanup_sessions()

    client_id = os.getenv("KEYCLOAK_CLIENT_ID", "medicare")
    redirect_uri = os.getenv("KEYCLOAK_REDIRECT_URI", "http://localhost:3000/callback")

    keycloak_auth_endpoint = (
        "http://127.0.0.1:8080/realms/HealthCare/protocol/openid-connect/auth"
    )

    state = generate_state()
    code_verifier = generate_code_verifier()
    code_challenge = code_challenge_s256(code_verifier)

    # store server-side
    _SERVER_SESSIONS[state] = {"code_verifier": code_verifier, "created": time.time()}

    params = {
        "client_id": client_id,
        "response_type": "code",
        "scope": "openid profile email",
        "redirect_uri": redirect_uri,
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
    }

    # Debug: log safe details to help troubleshoot redirect/PKCE issues.
    # NOTE: `code_verifier` is intentionally not logged.
    log.debug(
        "login start: state=%s code_challenge=%s client_id=%s redirect_uri=%s",
        state,
        code_challenge,
        client_id,
        redirect_uri,
    )

    url = f"{keycloak_auth_endpoint}?{urlencode(params)}"
    return RedirectResponse(url)


# Helper to retrieve a stored code_verifier by state (used by the callback handler).
def get_session_entry(state: str) -> Dict[str, object] | None:
    """Return the session entry for `state` without removing it."""
    return _SERVER_SESSIONS.get(state)


def consume_code_verifier(state: str) -> str | None:
    """Atomically remove and return the `code_verifier` for `state`.

    This prevents reuse/replay of the verifier while keeping the session
    entry available for storing tokens or other data.
    """
    entry = _SERVER_SESSIONS.get(state)
    if not entry:
        return None
    return entry.pop("code_verifier", None)