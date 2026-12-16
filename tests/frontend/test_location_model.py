from app.frontend.models import location_model


def test_geocode_parses_coordinates_and_finds_the_timezone(mock_api):
    mock_api["geocode"].return_value = {
        "display_name": "Toronto, Ontario, Canada",
        "lat": "43.6532",
        "lon": "-79.3832",
    }
    place = location_model.geocode("Toronto")
    assert place == location_model.GeocodedPlace(
        name="Toronto, Ontario, Canada",
        latitude=43.6532,
        longitude=-79.3832,
        timezone="America/Toronto",
    )
    mock_api["geocode"].assert_called_once_with("Toronto")


def test_geocode_not_found(mock_api):
    mock_api["geocode"].return_value = None
    assert location_model.geocode("Nowhereville") is None
