import os as _os
from datetime import date, datetime, timezone

import sqlcipher3
from sqlalchemy import (
    JSON,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    create_engine,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker
from sqlalchemy.pool import QueuePool

from app.common import paths, secrets
from app.common.constants import (
    DEFAULT_AI_PROVIDER,
    DEFAULT_ANTHROPIC_MODEL,
    DEFAULT_HOUSE_SYSTEM,
    DEFAULT_OLLAMA_MODEL,
    DEFAULT_OLLAMA_URL,
    DEFAULT_OPENAI_MODEL,
)
from app.common.logging_config import get_logger

_log = get_logger(__name__)

_SQLITE_MAGIC = secrets.SQLITE_PLAINTEXT_MAGIC


def utc_now() -> datetime:
    """The current time for a timestamp column: UTC, stored without tzinfo.

    Every DateTime column holds naive UTC; read one back with
    ``.replace(tzinfo=timezone.utc)`` before converting it for display.
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)


# Fetched lazily (and once) so importing this module never touches the keyring.
_db_key_cached: str | None = None


def _db_key() -> str:
    global _db_key_cached
    if _db_key_cached is None:
        _db_key_cached = secrets.get_db_key()
    return _db_key_cached


def _connect():
    conn = sqlcipher3.connect(str(paths.db_path()), check_same_thread=False)
    conn.execute(f"PRAGMA key = \"x'{_db_key()}'\"")
    return conn


# The URL is only cosmetic here: the DBAPI module and the connections both come
# from sqlcipher3. poolclass is explicit because SQLAlchemy would otherwise pick
# a pool based on the (in-memory-looking) URL.
engine = create_engine("sqlite://", module=sqlcipher3, creator=_connect, poolclass=QueuePool)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


class UserData(Base):
    __tablename__ = "user_data"

    user_id: Mapped[str] = mapped_column(String, primary_key=True, index=True)
    username: Mapped[str] = mapped_column(String, nullable=False, unique=True, index=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    birth_datetime: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    birth_timezone: Mapped[str] = mapped_column(String, nullable=False)
    birth_location: Mapped[str] = mapped_column(String, nullable=False)
    birth_lat: Mapped[float] = mapped_column(Float, nullable=False)
    birth_lon: Mapped[float] = mapped_column(Float, nullable=False)

    settings: Mapped["UserSettings"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    natal_chart: Mapped["NatalChart | None"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )


class UserSettings(Base):
    __tablename__ = "user_settings"

    user_id: Mapped[str] = mapped_column(String, ForeignKey("user_data.user_id"), primary_key=True)
    zodiac_system: Mapped[str] = mapped_column(String, nullable=False)
    house_system: Mapped[str] = mapped_column(String, nullable=False, default=DEFAULT_HOUSE_SYSTEM)
    ai_provider: Mapped[str] = mapped_column(String, nullable=False, default=DEFAULT_AI_PROVIDER)
    anthropic_key: Mapped[str | None] = mapped_column(String, nullable=True)
    openai_key: Mapped[str | None] = mapped_column(String, nullable=True)
    anthropic_model: Mapped[str] = mapped_column(
        String, nullable=False, default=DEFAULT_ANTHROPIC_MODEL
    )
    openai_model: Mapped[str] = mapped_column(String, nullable=False, default=DEFAULT_OPENAI_MODEL)
    ollama_url: Mapped[str] = mapped_column(String, nullable=False, default=DEFAULT_OLLAMA_URL)
    ollama_model: Mapped[str] = mapped_column(String, nullable=False, default=DEFAULT_OLLAMA_MODEL)

    user: Mapped["UserData"] = relationship(back_populates="settings")


class NatalChart(Base):
    __tablename__ = "natal_charts"

    user_id: Mapped[str] = mapped_column(String, ForeignKey("user_data.user_id"), primary_key=True)
    computed_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    positions: Mapped[dict] = mapped_column(JSON, nullable=False)
    house_cusps: Mapped[list[float] | None] = mapped_column(JSON, nullable=True)

    user: Mapped["UserData"] = relationship(back_populates="natal_chart")


class ConsultCache(Base):
    __tablename__ = "consult_cache"

    user_id: Mapped[str] = mapped_column(String, ForeignKey("user_data.user_id"), primary_key=True)
    horizon: Mapped[str] = mapped_column(String, primary_key=True)  # "today" | "longer_term"
    cached_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    content: Mapped[str] = mapped_column(String, nullable=False)

    user: Mapped["UserData"] = relationship()


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(
        String, ForeignKey("user_data.user_id"), index=True, nullable=False
    )
    role: Mapped[str] = mapped_column(String, nullable=False)  # "user" | "assistant"
    content: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    user: Mapped["UserData"] = relationship()


class Location(Base):
    __tablename__ = "locations"

    location_id: Mapped[str] = mapped_column(String, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String, nullable=False, unique=True, index=True)
    # Nullable: locations can be saved name-only (e.g. XML import) and
    # geocoded later when a chart needs coordinates.
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    timezone: Mapped[str | None] = mapped_column(String, nullable=True)


class DiaryEntry(Base):
    __tablename__ = "diary_entries"

    entry_id: Mapped[str] = mapped_column(String, primary_key=True, index=True)
    user_id: Mapped[str] = mapped_column(
        String, ForeignKey("user_data.user_id"), nullable=False, index=True
    )
    entry_date: Mapped[date] = mapped_column(Date, nullable=False)
    content: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    title: Mapped[str | None] = mapped_column(String, nullable=True)
    visual_cues: Mapped[str | None] = mapped_column(String, nullable=True)
    # pipe-delimited slugs: "|a|b|"
    categories: Mapped[str | None] = mapped_column(String, nullable=True)
    # free text; legacy data has e.g. "2h"
    entry_time: Mapped[str | None] = mapped_column(String, nullable=True)
    location_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("locations.location_id"), nullable=True
    )
    destination_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("locations.location_id"), nullable=True
    )
    segment_start: Mapped[int | None] = mapped_column(Integer, nullable=True, default=0)
    segment_color: Mapped[str | None] = mapped_column(String, nullable=True)  # "R,G,B"


def init_db() -> None:
    """Create tables and apply column migrations against the real database.

    Called once at backend startup — not at import — so merely importing this
    module (e.g. in tests, which use their own engine) never touches the user's
    database on disk.
    """
    paths.migrate_legacy_db()
    _encrypt_plaintext_db(paths.db_path(), _db_key())
    Base.metadata.create_all(bind=engine)

    # Migrate existing databases that predate AI settings columns.
    with engine.connect() as conn:
        for col, dflt in [
            ("ai_provider", "'ollama'"),
            ("anthropic_key", "NULL"),
            ("openai_key", "NULL"),
            ("anthropic_model", f"'{DEFAULT_ANTHROPIC_MODEL}'"),
            ("openai_model", f"'{DEFAULT_OPENAI_MODEL}'"),
            ("ollama_url", f"'{DEFAULT_OLLAMA_URL}'"),
            ("ollama_model", f"'{DEFAULT_OLLAMA_MODEL}'"),
        ]:
            try:
                conn.execute(
                    text(f"ALTER TABLE user_settings ADD COLUMN {col} TEXT DEFAULT {dflt}")
                )
                conn.commit()
            except Exception as e:
                if "duplicate column name" not in str(e).lower():
                    _log.error("Migration failed adding column %s: %s", col, e)

        # Migrate existing databases that predate structured diary entries.
        for col, decl in [
            ("title", "TEXT"),
            ("visual_cues", "TEXT"),
            ("categories", "TEXT"),
            ("entry_time", "TEXT"),
            ("location_id", "TEXT"),
            ("destination_id", "TEXT"),
            ("segment_start", "INTEGER DEFAULT 0"),
            ("segment_color", "TEXT"),
        ]:
            try:
                conn.execute(text(f"ALTER TABLE diary_entries ADD COLUMN {col} {decl}"))
                conn.commit()
            except Exception as e:
                if "duplicate column name" not in str(e).lower():
                    _log.error("Migration failed adding column %s: %s", col, e)

    _migrate_plaintext_api_keys()


def _encrypt_plaintext_db(path, key_hex: str) -> None:
    """One-time in-place conversion of a plaintext SQLite file to SQLCipher.

    A file that is missing, empty, or already encrypted is left alone. The
    plaintext original is only replaced after sqlcipher_export() succeeds.
    """
    if not path.exists():
        return
    with open(path, "rb") as f:
        if f.read(16) != _SQLITE_MAGIC:
            return
    tmp = path.with_name(path.name + ".enc-tmp")
    conn = sqlcipher3.connect(str(path))
    try:
        conn.execute(f"ATTACH DATABASE ? AS encrypted KEY \"x'{key_hex}'\"", (str(tmp),))
        conn.execute("SELECT sqlcipher_export('encrypted')")
        conn.execute("DETACH DATABASE encrypted")
    except Exception:
        tmp.unlink(missing_ok=True)
        raise
    finally:
        conn.close()
    _os.replace(tmp, path)
    # Sidecar files belong to the old plaintext database
    for suffix in ("-wal", "-shm"):
        (path.parent / (path.name + suffix)).unlink(missing_ok=True)
    _log.info("Encrypted existing database at %s", path)


def _migrate_plaintext_api_keys() -> None:
    """Move legacy plaintext API keys into the keyring (or encrypted column)."""
    db = SessionLocal()
    try:
        for row in db.query(UserSettings).all():
            changed = False
            for provider, col in (("anthropic", "anthropic_key"), ("openai", "openai_key")):
                moved, new_value = secrets.migrate_plaintext_value(
                    row.user_id, provider, getattr(row, col)
                )
                if moved:
                    setattr(row, col, new_value)
                    changed = True
            if changed:
                _log.info("Moved plaintext API key(s) to protected storage for %s", row.user_id)
        db.commit()
    finally:
        db.close()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
