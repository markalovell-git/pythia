"""The Settings provider list must offer exactly what the backend accepts."""
from app.common.constants import VALID_AI_PROVIDERS
from app.frontend.widgets import settings_view


def test_provider_dropdown_matches_backend_providers():
    assert {value for _, value in settings_view._AI_PROVIDERS} == VALID_AI_PROVIDERS


def test_every_provider_has_a_model_field():
    assert set(settings_view._PROVIDER_MODEL_FIELDS) == VALID_AI_PROVIDERS
