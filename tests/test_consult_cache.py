"""Consult cache: what counts as still current, and in whose timezone."""

from datetime import datetime

import pytest

from app.backend import consult_router


@pytest.fixture
def at(monkeypatch):
    """at("2026-12-16T23:30") sets the backend's clock (naive UTC)."""

    def set_now(iso):
        monkeypatch.setattr(consult_router, "utc_now", lambda: datetime.fromisoformat(iso))

    return set_now


def _store(client, user, horizon="today", content="reading"):
    r = client.put(f"/api/consult_cache/{user}/{horizon}", json={"content": content})
    assert r.status_code == 200


def _get(client, user, horizon="today", tz=None):
    params = {"tz": tz} if tz else {}
    return client.get(f"/api/consult_cache/{user}/{horizon}", params=params)


def test_round_trip(client, created_user, at):
    at("2026-12-16T15:00:00")
    _store(client, created_user, content="Mars is busy.")
    r = _get(client, created_user, tz="America/Toronto")
    assert r.status_code == 200
    assert r.json() == {"content": "Mars is busy.", "cached_at": "2026-12-16T15:00:00"}


def test_today_lasts_until_local_midnight_not_utc_midnight(client, created_user, at):
    # 22:00 UTC is 17:00 in Toronto; 02:00 UTC next day is still 21:00 there.
    at("2026-12-16T22:00:00")
    _store(client, created_user)
    at("2026-12-17T02:00:00")
    assert _get(client, created_user, tz="America/Toronto").status_code == 200
    assert _get(client, created_user, tz="UTC").status_code == 404


def test_today_expires_at_local_midnight(client, created_user, at):
    # 04:00 UTC is 23:00 on the 16th in Toronto; 05:30 UTC is 00:30 on the 17th.
    at("2026-12-17T04:00:00")
    _store(client, created_user)
    at("2026-12-17T05:30:00")
    assert _get(client, created_user, tz="America/Toronto").status_code == 404
    assert _get(client, created_user, tz="UTC").status_code == 200


def test_tz_defaults_to_utc(client, created_user, at):
    at("2026-12-16T22:00:00")
    _store(client, created_user)
    at("2026-12-17T02:00:00")
    assert _get(client, created_user).status_code == 404


def test_unknown_timezone_is_rejected(client, created_user):
    r = _get(client, created_user, tz="Mars/Olympus_Mons")
    assert r.status_code == 422
    assert "Mars/Olympus_Mons" in r.json()["detail"]


def test_longer_term_lasts_a_week(client, created_user, at):
    at("2026-12-01T12:00:00")
    _store(client, created_user, horizon="longer_term")
    at("2026-12-08T11:59:00")
    assert _get(client, created_user, horizon="longer_term").status_code == 200
    at("2026-12-08T12:00:00")
    assert _get(client, created_user, horizon="longer_term").status_code == 404


def test_bad_horizon_and_missing_entry(client, created_user):
    assert _get(client, created_user, horizon="tomorrow").status_code == 422
    assert _get(client, created_user).status_code == 404
