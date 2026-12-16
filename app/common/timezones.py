"""IANA timezone lookup from coordinates, shared by every place that geocodes."""

import os
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from timezonefinder import TimezoneFinder


@lru_cache(maxsize=1)
def _finder() -> TimezoneFinder:
    # Loading the timezone data takes a moment, so it happens on first use
    # rather than at import, and only once.
    return TimezoneFinder()


def timezone_at(lat: float, lon: float) -> str | None:
    """IANA timezone name at a point (e.g. "Europe/London"), or None if unknown."""
    return _finder().timezone_at(lat=lat, lng=lon)


def _valid(name: str | None) -> str | None:
    if not name:
        return None
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return None
    return name


def local_timezone_name() -> str:
    """This machine's IANA timezone (e.g. "America/Toronto"); "UTC" if unknown.

    Checks $TZ, then the /etc/localtime symlink, then /etc/timezone.
    """
    tz = _valid(os.environ.get("TZ", "").lstrip(":"))
    if tz:
        return tz
    try:
        target = str(Path("/etc/localtime").resolve())
    except OSError:
        target = ""
    if "zoneinfo/" in target:
        tz = _valid(target.split("zoneinfo/", 1)[1])
        if tz:
            return tz
    try:
        tz = _valid(Path("/etc/timezone").read_text().strip())
    except OSError:
        tz = None
    return tz or "UTC"
