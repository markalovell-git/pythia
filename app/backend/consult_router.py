from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.backend.dependencies import get_user_or_404
from app.common.database import ChatMessage, ConsultCache, UserData, get_db, utc_now

consult_router = APIRouter()

_LONGER_TERM_DAYS = 7


def _is_valid(entry: ConsultCache, tz: ZoneInfo) -> bool:
    now = utc_now()
    if entry.horizon == "today":
        # "Today" is the user's calendar day, so compare dates in their timezone;
        # both timestamps are naive UTC.
        def local_date(dt: datetime):
            return dt.replace(tzinfo=timezone.utc).astimezone(tz).date()

        return local_date(entry.cached_at) == local_date(now)
    return (now - entry.cached_at).days < _LONGER_TERM_DAYS


@consult_router.get("/consult_cache/{user_id}/{horizon}")
async def get_consult_cache(
    user_id: str,
    horizon: str,
    tz: str = "UTC",
    db: Session = Depends(get_db),
    user: UserData = Depends(get_user_or_404),
):
    """The cached reading if still current. tz is the client's IANA timezone,
    which decides when "today" rolls over."""
    if horizon not in ("today", "longer_term"):
        raise HTTPException(status_code=422, detail="horizon must be 'today' or 'longer_term'")
    try:
        zone = ZoneInfo(tz)
    except (ZoneInfoNotFoundError, ValueError) as e:
        raise HTTPException(status_code=422, detail=f"Unknown timezone {tz!r}") from e
    entry = (
        db.query(ConsultCache)
        .filter(ConsultCache.user_id == user_id, ConsultCache.horizon == horizon)
        .first()
    )
    if entry is None or not _is_valid(entry, zone):
        raise HTTPException(status_code=404, detail="No valid cache entry")
    return {"content": entry.content, "cached_at": entry.cached_at.isoformat()}


class CacheBody(BaseModel):
    content: str


@consult_router.put("/consult_cache/{user_id}/{horizon}")
async def set_consult_cache(
    user_id: str,
    horizon: str,
    body: CacheBody,
    db: Session = Depends(get_db),
    user: UserData = Depends(get_user_or_404),
):
    if horizon not in ("today", "longer_term"):
        raise HTTPException(status_code=422, detail="horizon must be 'today' or 'longer_term'")
    entry = (
        db.query(ConsultCache)
        .filter(ConsultCache.user_id == user_id, ConsultCache.horizon == horizon)
        .first()
    )
    now = utc_now()
    if entry is None:
        entry = ConsultCache(user_id=user_id, horizon=horizon, cached_at=now, content=body.content)
        db.add(entry)
    else:
        entry.cached_at = now
        entry.content = body.content
    db.commit()
    return {"status": "ok"}


# ── Chat history ────────────────────────────────────────────────────────────────


@consult_router.get("/chat_history/{user_id}")
async def get_chat_history(
    user_id: str,
    db: Session = Depends(get_db),
    user: UserData = Depends(get_user_or_404),
):
    rows = (
        db.query(ChatMessage).filter(ChatMessage.user_id == user_id).order_by(ChatMessage.id).all()
    )
    return [{"role": r.role, "content": r.content} for r in rows]


class ChatMessageBody(BaseModel):
    role: str
    content: str


@consult_router.post("/chat_history/{user_id}")
async def append_chat_message(
    user_id: str,
    body: ChatMessageBody,
    db: Session = Depends(get_db),
    user: UserData = Depends(get_user_or_404),
):
    if body.role not in ("user", "assistant"):
        raise HTTPException(status_code=422, detail="role must be 'user' or 'assistant'")
    now = utc_now()
    db.add(ChatMessage(user_id=user_id, role=body.role, content=body.content, created_at=now))
    db.commit()
    return {"status": "ok"}


@consult_router.delete("/chat_history/{user_id}")
async def clear_chat_history(
    user_id: str,
    db: Session = Depends(get_db),
    user: UserData = Depends(get_user_or_404),
):
    db.query(ChatMessage).filter(ChatMessage.user_id == user_id).delete()
    db.commit()
    return {"status": "ok"}
