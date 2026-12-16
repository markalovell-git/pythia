"""Settings: the provider list matches the backend; chart errors reach the user."""

import httpx
import pytest

from app.common.constants import VALID_AI_PROVIDERS
from app.frontend.widgets import settings_view


def test_provider_dropdown_offers_every_backend_provider(qtbot):
    view = settings_view.SettingsView()
    qtbot.addWidget(view)
    combo = view.ai_provider_combo
    assert {combo.itemData(i) for i in range(combo.count())} == VALID_AI_PROVIDERS


def test_every_provider_has_a_model_field():
    assert set(settings_view._PROVIDER_MODEL_FIELDS) == VALID_AI_PROVIDERS


# ── Chart errors surfaced to the Settings screen ───────────────────────────────


def _status_error(status, body):
    request = httpx.Request("POST", "http://test/api/calculate_natal_chart/u1")
    if isinstance(body, dict):
        response = httpx.Response(status, json=body, request=request)
    else:
        response = httpx.Response(status, text=body, request=request)
    return httpx.HTTPStatusError("boom", request=request, response=response)


@pytest.mark.parametrize(
    "status, body, message",
    [
        (
            422,
            {"detail": "Placidus is undefined this far from the equator"},
            "Placidus is undefined this far from the equator",
        ),
        (422, {}, "HTTP 422"),  # no detail: falls back to the status
        (500, "Internal Server Error", "HTTP 500"),  # not JSON at all
    ],
)
def test_chart_error_becomes_runtime_error_with_backend_detail(monkeypatch, status, body, message):
    error = _status_error(status, body)

    def fail(user_id):
        raise error

    monkeypatch.setattr(settings_view.chart_model, "calculate_chart", fail)
    with pytest.raises(RuntimeError) as info:
        settings_view._calculate_chart_detail("u1")
    assert str(info.value) == message
    assert info.value.__cause__ is error  # original error kept for debugging
