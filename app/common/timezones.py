"""IANA timezone lookup from coordinates, shared by every place that geocodes."""

from functools import lru_cache

from timezonefinder import TimezoneFinder


@lru_cache(maxsize=1)
def _finder() -> TimezoneFinder:
    # Loading the timezone data takes a moment, so it happens on first use
    # rather than at import, and only once.
    return TimezoneFinder()


def timezone_at(lat: float, lon: float) -> str | None:
    """IANA timezone name at a point (e.g. "Europe/London"), or None if unknown."""
    return _finder().timezone_at(lat=lat, lng=lon)
