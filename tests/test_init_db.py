"""init_db() against the real production engine (SQLCipher), not the in-memory
test engine from conftest.

paths.db_path is pointed at a temp file, and the autouse isolated_secrets
fixture supplies a throwaway DB key, so the user's own database and keyring
are never touched.
"""

import sqlite3

import pytest
import sqlcipher3
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.common import database, paths


@pytest.fixture
def real_db(tmp_path, monkeypatch):
    db_file = tmp_path / "pythia.db"
    monkeypatch.setattr(paths, "db_path", lambda: db_file)
    monkeypatch.setattr(paths, "_REPO_ROOT", tmp_path)  # no legacy sql_app.db
    monkeypatch.setattr(database, "_db_key_cached", None)
    database.engine.dispose()  # drop any pooled connection to another file
    assert database.paths.db_path() == db_file
    yield db_file
    database.engine.dispose()


def _columns(db_file, table):
    conn = sqlcipher3.connect(str(db_file))
    conn.execute(f"PRAGMA key = \"x'{database._db_key()}'\"")
    try:
        return {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
    finally:
        conn.close()


def test_init_db_creates_an_encrypted_database(real_db):
    database.init_db()

    assert real_db.read_bytes()[:16] != database._SQLITE_MAGIC
    with pytest.raises(sqlite3.DatabaseError):
        sqlite3.connect(str(real_db)).execute("SELECT * FROM user_data")
    assert "user_id" in _columns(real_db, "user_data")


def test_init_db_migrates_and_encrypts_a_legacy_plaintext_db(real_db):
    # Schema from before the AI settings and structured diary columns existed.
    conn = sqlite3.connect(str(real_db))
    conn.executescript("""
        CREATE TABLE user_settings (
            user_id TEXT PRIMARY KEY, zodiac_system TEXT NOT NULL,
            house_system TEXT NOT NULL);
        CREATE TABLE diary_entries (
            entry_id TEXT PRIMARY KEY, user_id TEXT NOT NULL, entry_date DATE NOT NULL,
            content TEXT NOT NULL, created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL);
        INSERT INTO user_settings VALUES ('u1', 'tropical', 'placidus');
    """)
    conn.close()

    database.init_db()

    assert real_db.read_bytes()[:16] != database._SQLITE_MAGIC
    settings_cols = _columns(real_db, "user_settings")
    for col in (
        "ai_provider",
        "anthropic_key",
        "openai_key",
        "anthropic_model",
        "openai_model",
        "ollama_url",
        "ollama_model",
    ):
        assert col in settings_cols, col
    diary_cols = _columns(real_db, "diary_entries")
    for col in (
        "title",
        "visual_cues",
        "categories",
        "entry_time",
        "location_id",
        "destination_id",
        "segment_start",
        "segment_color",
    ):
        assert col in diary_cols, col

    db = database.SessionLocal()
    try:
        row = db.query(database.UserSettings).one()
        assert row.ollama_model == database.DEFAULT_OLLAMA_MODEL
    finally:
        db.close()


def test_init_db_moves_plaintext_api_keys_out_of_the_db(real_db):
    plain = create_engine(f"sqlite:///{real_db}")
    database.Base.metadata.create_all(bind=plain)
    with sessionmaker(bind=plain)() as s:
        s.add(
            database.UserSettings(
                user_id="u1", zodiac_system="tropical", anthropic_key="sk-ant-plain"
            )
        )
        s.commit()
    plain.dispose()

    database.init_db()

    db = database.SessionLocal()
    try:
        row = db.query(database.UserSettings).one()
        assert row.anthropic_key.startswith("enc:")
        assert "sk-ant-plain" not in row.anthropic_key
    finally:
        db.close()


def test_init_db_is_idempotent(real_db):
    database.init_db()
    database.engine.dispose()
    database.init_db()  # second startup: no re-encryption, no migration errors
    assert "ollama_model" in _columns(real_db, "user_settings")
