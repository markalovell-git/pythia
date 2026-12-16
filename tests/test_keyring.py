"""The OS-keyring half of app.common.secrets, against an in-memory fake keyring.

The autouse isolated_secrets fixture turns the keyring off for every other
test; these turn it back on with a fake keyring module so the user's real
keyring is never touched. paths.db_path points into tmp_path.
"""

import sqlite3
import sys

import pytest
import sqlcipher3

from app.common import paths, secrets


class FakeKeyring:
    def __init__(self, available=True):
        self.store: dict[tuple[str, str], str] = {}
        self.available = available

    def _check(self):
        if not self.available:
            raise RuntimeError("Secret Service not running")

    def get_password(self, service, name):
        self._check()
        return self.store.get((service, name))

    def set_password(self, service, name, value):
        self._check()
        self.store[(service, name)] = value

    def delete_password(self, service, name):
        self._check()
        self.store.pop((service, name), None)


@pytest.fixture
def fake_keyring(monkeypatch, tmp_path):
    kr = FakeKeyring()
    monkeypatch.setitem(sys.modules, "keyring", kr)
    monkeypatch.setattr(secrets, "keyring_enabled", True)
    monkeypatch.setattr(paths, "db_path", lambda: tmp_path / "pythia.db")
    return kr


DB_KEY = ("Pythia", "database")


def _keyfile():
    return secrets._db_keyfile_path()


def _make_encrypted_db():
    conn = sqlcipher3.connect(str(paths.db_path()))
    conn.execute(f"PRAGMA key = \"x'{'ab' * 32}'\"")
    conn.execute("CREATE TABLE t (x TEXT)")
    conn.commit()
    conn.close()


def _make_plaintext_db():
    sqlite3.connect(str(paths.db_path())).executescript("CREATE TABLE t (x TEXT);")


# ── Database key ───────────────────────────────────────────────────────────────


def test_db_key_comes_from_the_keyring(fake_keyring):
    fake_keyring.store[DB_KEY] = "cd" * 32
    assert secrets.get_db_key() == "cd" * 32
    assert not _keyfile().exists()


def test_first_run_stores_a_new_key_in_the_keyring_only(fake_keyring):
    key = secrets.get_db_key()
    assert fake_keyring.store[DB_KEY] == key
    assert len(key) == 64
    assert not _keyfile().exists()


def test_file_key_is_promoted_into_the_keyring_and_file_removed(fake_keyring):
    _keyfile().write_text("ef" * 32)
    assert secrets.get_db_key() == "ef" * 32
    assert fake_keyring.store[DB_KEY] == "ef" * 32
    assert not _keyfile().exists()


def test_without_keyring_or_db_the_key_goes_to_a_file(fake_keyring):
    fake_keyring.available = False
    key = secrets.get_db_key()
    assert _keyfile().read_text() == key


def test_without_keyring_an_existing_key_file_is_used(fake_keyring):
    fake_keyring.available = False
    _keyfile().write_text("12" * 32)
    assert secrets.get_db_key() == "12" * 32


def test_legacy_plaintext_db_still_gets_a_new_key(fake_keyring):
    # Pre-encryption databases have no key yet; init_db encrypts them with this one.
    _make_plaintext_db()
    key = secrets.get_db_key()
    assert fake_keyring.store[DB_KEY] == key


def test_keyring_unavailable_with_encrypted_db_refuses_new_key(fake_keyring):
    # The key was promoted into the keyring (file removed); now the keyring is down.
    _make_encrypted_db()
    fake_keyring.available = False
    with pytest.raises(secrets.DBKeyMissingError, match="encrypted"):
        secrets.get_db_key()
    assert not _keyfile().exists()  # no wrong key left behind for next time


def test_keyring_reset_with_encrypted_db_refuses_new_key(fake_keyring):
    # Keyring answers but no longer holds the key: must not save a wrong one.
    _make_encrypted_db()
    with pytest.raises(secrets.DBKeyMissingError):
        secrets.get_db_key()
    assert DB_KEY not in fake_keyring.store
    assert not _keyfile().exists()


def test_empty_db_file_is_not_treated_as_encrypted(fake_keyring):
    paths.db_path().touch()
    assert len(secrets.get_db_key()) == 64


# ── API keys ───────────────────────────────────────────────────────────────────


def test_api_key_round_trips_through_the_keyring(fake_keyring):
    assert secrets.set_api_key("u1", "anthropic", "sk-ant-1") is None  # nothing in the DB
    assert fake_keyring.store[("Pythia", "u1/anthropic")] == "sk-ant-1"
    assert secrets.get_api_key("u1", "anthropic", None) == "sk-ant-1"


def test_keyring_value_wins_over_db_value(fake_keyring):
    fake_keyring.store[("Pythia", "u1/openai")] = "from-keyring"
    assert secrets.get_api_key("u1", "openai", "legacy-plain") == "from-keyring"


def test_api_key_falls_back_to_encrypted_column_without_keyring(fake_keyring):
    fake_keyring.available = False
    stored = secrets.set_api_key("u1", "anthropic", "sk-ant-2")
    assert stored.startswith("enc:")
    assert secrets.get_api_key("u1", "anthropic", stored) == "sk-ant-2"


def test_delete_api_key_removes_it_from_the_keyring(fake_keyring):
    secrets.set_api_key("u1", "anthropic", "sk-ant-3")
    secrets.delete_api_key("u1", "anthropic")
    assert ("Pythia", "u1/anthropic") not in fake_keyring.store


def test_delete_api_key_tolerates_an_unavailable_keyring(fake_keyring):
    fake_keyring.available = False
    secrets.delete_api_key("u1", "anthropic")  # must not raise
