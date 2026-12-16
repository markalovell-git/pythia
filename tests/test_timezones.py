from app.common.timezones import _finder, timezone_at


def test_timezone_at_known_cities():
    assert timezone_at(51.5074, -0.1278) == "Europe/London"
    assert timezone_at(41.88, -87.63) == "America/Chicago"


def test_finder_is_built_once():
    assert _finder() is _finder()
