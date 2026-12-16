"""Consult page: cached/generated readings, regenerate, and chat.

The API is mocked (mock_api) and llm_client.stream_chat is replaced by a fake
that streams canned chunks, so no model or backend is involved.
"""

import threading
import time

import pytest
from PyQt6.QtWidgets import QLabel, QMessageBox

from app.frontend.models.chart_model import ChartData, TransitData
from app.frontend.models.user_model import UserDetail
from app.frontend.services import llm_client
from app.frontend.widgets import consult_view as cv

AI = {"ai_provider": "ollama", "ollama_model": "m"}


class FakeLLM:
    """Stands in for llm_client.stream_chat. Each call takes the next script:
    a list of chunks, an Exception to raise, or a threading.Event to wait on
    (to hold a stream open) before yielding "late"."""

    def __init__(self):
        self.scripts = []
        self.calls = []

    def __call__(self, **kwargs):
        self.calls.append(kwargs)
        script = self.scripts.pop(0) if self.scripts else ["ok."]
        if isinstance(script, Exception):
            raise script
        if isinstance(script, threading.Event):
            script.wait(5)
            yield "late "
            yield "chunk."
            return
        for chunk in script:
            if isinstance(chunk, Exception):
                raise chunk  # fail part-way through the stream
            yield chunk


@pytest.fixture
def llm(monkeypatch):
    fake = FakeLLM()
    monkeypatch.setattr(llm_client, "stream_chat", fake)
    monkeypatch.setattr(llm_client, "build_consult_payload", lambda *a: f"PAYLOAD {a[-1]}")
    return fake


@pytest.fixture
def view(qtbot, mock_api, monkeypatch, llm):
    natal = ChartData(user_id="u1", zodiac_system="tropical", positions={}, computed_at="x")
    transits = TransitData(date="2026-12-16", transits=[])
    user = UserDetail(
        user_id="u1",
        username="ada",
        name="Ada",
        birth_datetime="1990-01-01T12:00:00",
        birth_timezone="UTC",
        birth_location="London",
        birth_lat=51.5,
        birth_lon=0.0,
    )
    monkeypatch.setattr(cv.chart_model, "get_ai_settings", lambda uid: dict(AI))
    monkeypatch.setattr(cv.chart_model, "load_chart", lambda uid: natal)
    monkeypatch.setattr(cv.chart_model, "load_transits", lambda uid: transits)
    monkeypatch.setattr(cv.chart_model, "load_transit_windows", lambda uid: [])
    monkeypatch.setattr(cv.user_model, "get_user", lambda uid: user)
    mock_api["get_chat_history"].return_value = []
    mock_api["get_consult_cache"].return_value = None
    w = cv.ConsultView()
    qtbot.addWidget(w)
    return w


def _text(scroll) -> str:
    return scroll.toPlainText()


def _wait_readings(qtbot, view):
    qtbot.waitUntil(lambda: view._today_done and view._longer_done, timeout=3000)


def _bubbles(view) -> list[str]:
    return [b.text() for b in view._chat_inner.findChildren(QLabel)]


def _settle(qtbot, view):
    # Let fire-and-forget workers finish so their calls are recorded.
    qtbot.waitUntil(lambda: not view._bg_workers, timeout=3000)


# ── Readings ──────────────────────────────────────────────────────────────────


def test_cached_readings_are_shown_without_calling_the_model(qtbot, view, mock_api, llm):
    mock_api["get_consult_cache"].side_effect = lambda uid, horizon: {
        "content": f"cached {horizon}",
        "cached_at": "2026-12-01T10:00:00",
    }
    view.load("u1")
    _wait_readings(qtbot, view)

    assert _text(view._today_scroll) == "cached today"
    assert _text(view._longer_scroll) == "cached longer_term"
    assert view._longer_generated_label.text() == "Generated 1 Dec 2026"
    assert llm.calls == []


def test_cached_date_is_shown_in_local_time(qtbot, view, mock_api, monkeypatch):
    # The backend sends naive UTC; 03:00 UTC on 1 Dec is still 30 Nov in Chicago.
    mock_api["get_consult_cache"].side_effect = lambda uid, horizon: {
        "content": "cached",
        "cached_at": "2026-12-01T03:00:00",
    }
    monkeypatch.setenv("TZ", "America/Chicago")
    time.tzset()
    try:
        view.load("u1")
        _wait_readings(qtbot, view)
        assert view._longer_generated_label.text() == "Generated 30 Nov 2026"
    finally:
        monkeypatch.undo()
        time.tzset()


def test_missing_cache_generates_and_stores_both_readings(qtbot, view, mock_api, llm):
    llm.scripts = [["Today ", "is good."], ["The year ", "ahead."]]
    view.load("u1")
    _wait_readings(qtbot, view)
    _settle(qtbot, view)

    assert {_text(view._today_scroll), _text(view._longer_scroll)} == {
        "Today is good.",
        "The year ahead.",
    }
    stored = {c.args[1]: c.args[2] for c in mock_api["set_consult_cache"].call_args_list}
    assert stored == {"today": _text(view._today_scroll), "longer_term": _text(view._longer_scroll)}
    assert view._regen_btn.isEnabled()
    assert view._provider_label.text() == "Provider: Ollama (local)"


def test_transit_bar_uses_the_shared_category_colours(qtbot, view, monkeypatch):
    from app.frontend.models.chart_model import PlanetPosition, Transit
    from app.frontend.widgets.chart_info import TRANSIT_BADGE_COLORS

    p = PlanetPosition(longitude=0.0, sign="Aries", degree=0.0)
    view._transits = TransitData(
        date="2026-12-16",
        transits=[
            Transit("Saturn", "Sun", "square", 1.0, p, p, category="major"),
            Transit("Mars", "Moon", "trine", 2.0, p, p, category="notable"),
            Transit("Venus", "Mars", "sextile", 3.0, p, p, category="minor"),
        ],
    )
    view._populate_transit_bar()
    html = view._transit_bar.text()
    assert f"color:{TRANSIT_BADGE_COLORS['major']};'>Saturn □ Sun" in html
    assert f"color:{TRANSIT_BADGE_COLORS['notable']};'>Mars △ Moon" in html
    assert "Venus" not in html  # only major and notable are shown


def test_generation_waits_for_ai_settings(qtbot, view, llm, monkeypatch):
    # Generating before the settings arrive would silently use Ollama defaults
    # for a Claude/OpenAI user.
    monkeypatch.setattr(cv.chart_model, "get_ai_settings", lambda uid: {})
    view.load("u1")
    qtbot.wait(300)
    assert llm.calls == []
    assert not view._generated


def test_model_error_is_shown_and_not_cached(qtbot, view, mock_api, llm):
    llm.scripts = [RuntimeError("model not found"), RuntimeError("model not found")]
    view.load("u1")
    _wait_readings(qtbot, view)
    _settle(qtbot, view)

    assert _text(view._today_scroll) == "Error: model not found"
    assert _text(view._longer_scroll) == "Error: model not found"
    mock_api["set_consult_cache"].assert_not_called()


def test_failure_part_way_through_shows_the_error_and_caches_nothing(qtbot, view, mock_api, llm):
    cut = RuntimeError("stream cut")
    llm.scripts = [["Half a ", cut], ["Half a ", cut]]
    view.load("u1")
    _wait_readings(qtbot, view)
    _settle(qtbot, view)

    assert _text(view._today_scroll) == "Error: stream cut"
    assert _text(view._longer_scroll) == "Error: stream cut"
    mock_api["set_consult_cache"].assert_not_called()


def test_regenerate_skips_the_cache_and_refetches_settings(qtbot, view, mock_api, llm, monkeypatch):
    mock_api["get_consult_cache"].side_effect = lambda uid, h: {"content": f"old {h}"}
    view.load("u1")
    _wait_readings(qtbot, view)
    monkeypatch.setattr(cv.chart_model, "get_ai_settings", lambda uid: {"ai_provider": "anthropic"})
    llm.scripts = [["fresh."], ["fresh."]]

    view._regen_btn.click()
    qtbot.waitUntil(lambda: _text(view._today_scroll) == "fresh.", timeout=3000)
    _wait_readings(qtbot, view)

    assert _text(view._longer_scroll) == "fresh."
    assert view._provider_label.text() == "Provider: Claude (Anthropic)"
    assert {c["provider"] for c in llm.calls} == {"anthropic"}


def test_regenerate_mid_stream_does_not_mix_the_two_readings(qtbot, view, mock_api, llm):
    # Regenerate is enabled while the first readings are still streaming. The
    # superseded streams must not write into the new ones.
    hold = threading.Event()
    llm.scripts = [hold, hold, ["new today."], ["new longer."]]
    view.load("u1")
    qtbot.waitUntil(lambda: len(llm.calls) == 2, timeout=3000)

    view._regen_btn.click()
    qtbot.waitUntil(lambda: len(llm.calls) == 4, timeout=3000)
    qtbot.waitUntil(lambda: view._today_done and view._longer_done, timeout=3000)
    hold.set()  # the old streams now finish
    qtbot.wait(300)

    readings = {_text(view._today_scroll), _text(view._longer_scroll)}
    assert readings == {"new today.", "new longer."}
    _settle(qtbot, view)
    cached = {c.args[2] for c in mock_api["set_consult_cache"].call_args_list}
    assert cached == {"new today.", "new longer."}


# ── Chat ──────────────────────────────────────────────────────────────────────


def test_chat_history_is_rendered_on_load(qtbot, view, mock_api):
    mock_api["get_chat_history"].return_value = [
        {"role": "user", "content": "Hi"},
        {"role": "assistant", "content": "Hello."},
    ]
    view.load("u1")
    qtbot.waitUntil(lambda: len(_bubbles(view)) == 2, timeout=3000)
    assert _bubbles(view) == ["Hi", "Hello."]


def _ready_for_chat(qtbot, view, llm):
    llm.scripts = [["t."], ["l."]]
    view.load("u1")
    _wait_readings(qtbot, view)


def test_chat_reply_is_shown_trimmed_and_both_turns_saved(qtbot, view, mock_api, llm):
    _ready_for_chat(qtbot, view, llm)
    llm.scripts = [["Mars is ", "strong. And then"]]

    view._chat_input.setText("  How is Mars?  ")
    view._send_btn.click()
    qtbot.waitUntil(lambda: view._chat_worker is None, timeout=3000)
    _settle(qtbot, view)

    assert _bubbles(view) == ["How is Mars?", "Mars is strong."]
    saved = [c.args[1:] for c in mock_api["append_chat_message"].call_args_list]
    assert sorted(saved) == [("assistant", "Mars is strong."), ("user", "How is Mars?")]
    sent = llm.calls[-1]
    assert sent["think"] is False
    assert sent["messages"][-1] == {"role": "user", "content": "How is Mars?"}
    # (the two readings stream concurrently, so either may have got "t.")
    assert f"DAILY READING:\n{view._today_text}" in sent["system"]
    assert f"LONGER-TERM READING:\n{view._longer_text}" in sent["system"]


def test_chat_error_drops_the_turn_and_saves_nothing(qtbot, view, mock_api, llm):
    _ready_for_chat(qtbot, view, llm)
    llm.scripts = [RuntimeError("connection refused")]

    view._chat_input.setText("Hello?")
    view._send_btn.click()
    qtbot.waitUntil(lambda: view._chat_worker is None, timeout=3000)
    _settle(qtbot, view)

    assert _bubbles(view) == ["Hello?", "Error: connection refused"]
    assert view._chat_history == []
    assert view._send_btn.isEnabled()
    mock_api["append_chat_message"].assert_not_called()


def test_blank_message_is_not_sent(qtbot, view, llm):
    _ready_for_chat(qtbot, view, llm)
    calls = len(llm.calls)
    view._chat_input.setText("   ")
    view._send_btn.click()
    assert len(llm.calls) == calls
    assert _bubbles(view) == []


@pytest.mark.parametrize(
    "answer, cleared",
    [(QMessageBox.StandardButton.Yes, True), (QMessageBox.StandardButton.No, False)],
)
def test_clear_chat_asks_first(qtbot, view, mock_api, monkeypatch, answer, cleared):
    mock_api["get_chat_history"].return_value = [{"role": "user", "content": "Hi"}]
    view.load("u1")
    qtbot.waitUntil(lambda: len(_bubbles(view)) == 1, timeout=3000)
    monkeypatch.setattr(QMessageBox, "question", lambda *a: answer)

    view._clear_chat_btn.click()
    _settle(qtbot, view)

    assert (view._chat_history == []) is cleared
    assert mock_api["clear_chat_history"].called is cleared
