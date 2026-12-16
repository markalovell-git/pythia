"""Consult page data: cached readings and the chat thread."""

from dataclasses import dataclass
from datetime import datetime, timezone

from app.frontend import api_client


@dataclass
class CachedReading:
    content: str
    cached_at: datetime | None  # timezone-aware UTC; None if the backend sent none


def _parse_cached_at(raw: str | None) -> datetime | None:
    if not raw:
        return None
    try:
        # Stored as naive UTC.
        return datetime.fromisoformat(raw).replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def get_cached_reading(user_id: str, horizon: str) -> CachedReading | None:
    """The cached "today" or "longer_term" reading if still current, else None."""
    raw = api_client.get_consult_cache(user_id, horizon)
    if not raw:
        return None
    return CachedReading(content=raw["content"], cached_at=_parse_cached_at(raw.get("cached_at")))


def save_reading(user_id: str, horizon: str, content: str) -> None:
    api_client.set_consult_cache(user_id, horizon, content)


def load_chat_history(user_id: str) -> list[dict[str, str]]:
    """The saved thread, oldest first, as {"role", "content"} messages."""
    return [
        {"role": m["role"], "content": m["content"]} for m in api_client.get_chat_history(user_id)
    ]


def save_chat_message(user_id: str, role: str, content: str) -> None:
    api_client.append_chat_message(user_id, role, content)


def clear_chat_history(user_id: str) -> None:
    api_client.clear_chat_history(user_id)
