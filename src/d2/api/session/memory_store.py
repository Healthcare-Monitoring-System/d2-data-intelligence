"""In-memory server-side session store for tokens.

Sessions are keyed by session_id (UUID). The session_id is stored in a secure cookie,
while tokens and user identity remain server-side.

This design:
- Keeps tokens off the frontend (secure)
- Uses minimal cookie data (session_id only)
- Allows easy migration to Redis (same interface)
"""

import logging
import uuid
from typing import Any, Dict

log = logging.getLogger(__name__)

# Global in-memory store: {session_id: {key: value}}
_SESSIONS: Dict[str, Dict[str, Any]] = {}


class InMemorySessionStore:
    """Server-side session store using in-memory dict.
    
    Use for development; migrate to Redis for production.
    """

    @staticmethod
    def create_session(data: Dict[str, Any]) -> str:
        """Create a new session and store data. Returns session_id.
        
        Args:
            data: Session data dict (access_token, refresh_token, id_token, sub, etc.)
            
        Returns:
            session_id (UUID string)
        """
        session_id = str(uuid.uuid4())
        _SESSIONS[session_id] = data
        log.debug(f"session created: session_id={session_id}")
        return session_id

    @staticmethod
    def get_session(session_id: str) -> Dict[str, Any] | None:
        """Retrieve session data by session_id.
        
        Args:
            session_id: Session ID to lookup
            
        Returns:
            Session dict or None if not found
        """
        data = _SESSIONS.get(session_id)
        log.debug(f"session.get({session_id}): found={data is not None}")
        return data

    @staticmethod
    def update_session(session_id: str, data: Dict[str, Any]) -> None:
        """Update/merge session data.
        
        Args:
            session_id: Session ID to update
            data: Dict to merge into session
        """
        if session_id in _SESSIONS:
            _SESSIONS[session_id].update(data)
            log.debug(f"session.update({session_id})")

    @staticmethod
    def delete_session(session_id: str) -> None:
        """Delete session by session_id.
        
        Args:
            session_id: Session ID to delete
        """
        _SESSIONS.pop(session_id, None)
        log.debug(f"session.delete({session_id})")

    @staticmethod
    def get_all_sessions() -> Dict[str, Dict[str, Any]]:
        """Debug: return all sessions (for testing/debugging only).
        
        WARNING: Do not expose this endpoint in production.
        
        Returns:
            Dict of all sessions {session_id: session_data}
        """
        return dict(_SESSIONS)
