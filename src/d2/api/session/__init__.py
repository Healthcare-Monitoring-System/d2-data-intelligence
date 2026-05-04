"""Server-side session storage: session data in memory, session_id in secure cookie.

In-memory store for development; migrate to Redis for production.
"""

from .memory_store import InMemorySessionStore

__all__ = ["InMemorySessionStore"]
