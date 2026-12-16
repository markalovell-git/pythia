from dataclasses import dataclass

from app.common.timezones import timezone_at
from app.frontend import api_client


@dataclass
class Location:
    location_id: str
    name: str
    latitude: float | None = None
    longitude: float | None = None
    timezone: str | None = None


@dataclass
class GeocodedPlace:
    name: str
    latitude: float
    longitude: float
    timezone: str | None  # looked up from the coordinates; None if unknown


def geocode(query: str) -> GeocodedPlace | None:
    """Look a place name up; None if nothing matched."""
    raw = api_client.geocode(query)
    if not raw:
        return None
    lat, lon = float(raw["lat"]), float(raw["lon"])
    return GeocodedPlace(
        name=raw["display_name"], latitude=lat, longitude=lon, timezone=timezone_at(lat, lon)
    )


def search_locations(q: str = "") -> list[Location]:
    return [Location(**r) for r in api_client.get_locations(q)]


def create_location(
    name: str,
    latitude: float | None = None,
    longitude: float | None = None,
    timezone: str | None = None,
) -> Location:
    raw = api_client.create_location(
        {
            "name": name,
            "latitude": latitude,
            "longitude": longitude,
            "timezone": timezone,
        }
    )
    return Location(**raw)
