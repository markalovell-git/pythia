from datetime import datetime, timezone

from app.frontend.models import consult_model


def test_cached_reading_parses_the_utc_timestamp(mock_api):
    mock_api["get_consult_cache"].return_value = {
        "content": "Mars is busy.",
        "cached_at": "2026-12-16T22:00:00",
    }
    reading = consult_model.get_cached_reading("u1", "today")
    assert reading == consult_model.CachedReading(
        content="Mars is busy.",
        cached_at=datetime(2026, 12, 16, 22, tzinfo=timezone.utc),
    )
    mock_api["get_consult_cache"].assert_called_once_with("u1", "today")


def test_cached_reading_missing_or_undated(mock_api):
    mock_api["get_consult_cache"].return_value = None
    assert consult_model.get_cached_reading("u1", "today") is None
    mock_api["get_consult_cache"].return_value = {"content": "x", "cached_at": "garbage"}
    assert consult_model.get_cached_reading("u1", "today").cached_at is None


def test_chat_history_keeps_only_role_and_content(mock_api):
    mock_api["get_chat_history"].return_value = [
        {"id": 1, "role": "user", "content": "Hi", "created_at": "2026-12-16T10:00:00"},
        {"id": 2, "role": "assistant", "content": "Hello.", "created_at": "2026-12-16T10:00:05"},
    ]
    assert consult_model.load_chat_history("u1") == [
        {"role": "user", "content": "Hi"},
        {"role": "assistant", "content": "Hello."},
    ]


def test_writes_pass_through(mock_api):
    consult_model.save_reading("u1", "longer_term", "text")
    consult_model.save_chat_message("u1", "user", "Hi")
    consult_model.clear_chat_history("u1")
    mock_api["set_consult_cache"].assert_called_once_with("u1", "longer_term", "text")
    mock_api["append_chat_message"].assert_called_once_with("u1", "user", "Hi")
    mock_api["clear_chat_history"].assert_called_once_with("u1")
