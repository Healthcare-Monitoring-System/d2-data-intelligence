"""Session manager abstraction for auth state and tokens."""

from abc import ABC, abstractmethod
from typing import Any, Dict


class SessionManager(ABC):
    """Abstract interface for session storage (cookies, Redis, etc.)."""

    @abstractmethod
    async def get(self, key: str, default: Any = None) -> Any:
        """Retrieve a session value."""
        pass

    @abstractmethod
    async def set(self, key: str, value: Any) -> None:
        """Store a session value."""
        pass

    @abstractmethod
    async def delete(self, key: str) -> None:
        """Delete a session key."""
        pass

    @abstractmethod
    async def get_all(self) -> Dict[str, Any]:
        """Retrieve entire session dict."""
        pass

    @abstractmethod
    async def clear(self) -> None:
        """Clear all session data."""
        pass
