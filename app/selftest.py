"""Headless smoke test of the bundled data layer — no Qt, no display.

Run via ``pythia --selftest``. Validates that a packaged build can load the
ephemeris (skyfield + de421.bsp), resolve a timezone (timezonefinder and its
flatbuffers/h3 data), open an encrypted database through the same SQLAlchemy +
sqlcipher3 setup the app uses, and import the keyring backends that PyInstaller
can't discover on its own — independent of the GUI. CI uses this as a release
gate.

It never touches the user's own database or keyring: the database check uses a
throwaway file and key in a temp directory.
"""
import os
import sys
import tempfile
from datetime import datetime, timezone


def _check_encrypted_db() -> None:
    """Create, reopen and read an encrypted DB the way app.common.database does."""
    import sqlcipher3
    from sqlalchemy import create_engine, text
    from sqlalchemy.pool import QueuePool

    from app.common.database import Base, _SQLITE_MAGIC  # pulls in the ORM models

    key = os.urandom(32).hex()
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "selftest.db")

        def connect():
            conn = sqlcipher3.connect(path, check_same_thread=False)
            conn.execute(f"PRAGMA key = \"x'{key}'\"")
            return conn

        for _ in range(2):  # second pass reopens the existing encrypted file
            engine = create_engine("sqlite://", module=sqlcipher3, creator=connect,
                                   poolclass=QueuePool)
            Base.metadata.create_all(bind=engine)
            with engine.connect() as conn:
                count = conn.execute(text("SELECT count(*) FROM user_data")).scalar()
            engine.dispose()
            assert count == 0, "unexpected rows in a fresh database"

        with open(path, "rb") as f:
            assert f.read(16) != _SQLITE_MAGIC, "database file is not encrypted"


def _check_keyring() -> str:
    """Import the backends listed as hidden imports; report the active one."""
    import keyring
    import keyring.backends.SecretService  # noqa: F401
    import keyring.backends.kwallet  # noqa: F401
    return type(keyring.get_keyring()).__name__


def run() -> int:
    try:
        from app.version import get_version
        from app.common import runtime
        from app.astrology.chart import compute_planet_positions

        positions = compute_planet_positions(
            datetime(2000, 1, 1, 12, tzinfo=timezone.utc), "tropical"
        )
        assert "Sun" in positions, "Sun missing from computed positions"

        from timezonefinder import TimezoneFinder
        tz = TimezoneFinder().timezone_at(lat=51.5074, lng=-0.1278)
        assert tz, "timezone lookup returned nothing"

        _check_encrypted_db()
        keyring_backend = _check_keyring()

        sign = positions["Sun"]["sign"]
        print(
            f"selftest OK — {get_version()}; Sun in {sign}; tz={tz}; "
            f"sqlcipher OK; keyring={keyring_backend}; "
            f"self-update={'yes' if runtime.can_self_update() else 'no'}"
        )
        return 0
    except Exception as e:
        print(f"selftest FAILED: {e}", file=sys.stderr)
        return 1
