from app.common.timezones import _finder, timezone_at


def test_timezone_at_known_cities():
    assert timezone_at(51.5074, -0.1278) == "Europe/London"
    assert timezone_at(41.88, -87.63) == "America/Chicago"


def test_finder_is_built_once():
    assert _finder() is _finder()


def test_local_timezone_prefers_tz_env(monkeypatch):
    from app.common.timezones import local_timezone_name

    monkeypatch.setenv("TZ", ":Asia/Tokyo")
    assert local_timezone_name() == "Asia/Tokyo"


def test_local_timezone_ignores_a_bogus_tz_env(monkeypatch):
    from zoneinfo import ZoneInfo

    from app.common.timezones import local_timezone_name

    monkeypatch.setenv("TZ", "not/a_zone")
    name = local_timezone_name()
    assert name != "not/a_zone"
    ZoneInfo(name)  # whatever it falls back to is a real zone


def test_consult_cache_lookup_sends_the_local_timezone(monkeypatch):
    import httpx

    from app.frontend import api_client

    sent = {}

    def fake_get(url, params=None, timeout=None):
        sent.update(url=url, params=params)
        return httpx.Response(404, request=httpx.Request("GET", url))

    monkeypatch.setenv("TZ", "America/Toronto")
    monkeypatch.setattr(api_client.httpx, "get", fake_get)
    assert api_client.get_consult_cache("u1", "today") is None
    assert sent["url"].endswith("/consult_cache/u1/today")
    assert sent["params"] == {"tz": "America/Toronto"}
