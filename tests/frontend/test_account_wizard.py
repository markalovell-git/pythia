"""The profile-creation wizard, driven page by page with the API mocked."""

import httpx
import pytest
from PyQt6.QtCore import QDate, QTime
from PyQt6.QtWidgets import QMessageBox, QWizard

from app.frontend.widgets.account_wizard import AccountWizard

CHICAGO = {"display_name": "Chicago, Cook County, Illinois", "lat": "41.88", "lon": "-87.63"}
TROMSO = {"display_name": "Tromsø, Norway", "lat": "69.65", "lon": "18.96"}


@pytest.fixture
def wizard(qtbot, mock_api, monkeypatch):
    mock_api["get_user_by_username"].return_value = None
    mock_api["geocode"].return_value = CHICAGO
    mock_api["submit_user_data"].return_value = {"user_id": "new-user"}
    mock_api["get_natal_chart"].return_value = {
        "user_id": "new-user",
        "zodiac_system": "tropical",
        "positions": {},
        "house_cusps": [],
        "computed_at": "2026-01-01T00:00:00",
    }
    errors = []
    monkeypatch.setattr(QMessageBox, "critical", lambda *args: errors.append(args[2]))
    w = AccountWizard()
    w.errors = errors
    qtbot.addWidget(w)
    w.show()
    return w


def _finish(wizard):
    return wizard.button(QWizard.WizardButton.FinishButton)


def _fill_basic(wizard, name="Ada Lovelace", username="ada"):
    wizard._info_page.name_edit.setText(name)
    wizard._info_page.username_edit.setText(username)


def _search(qtbot, wizard, query="Chicago"):
    page = wizard._location_page
    page.search_edit.setText(query)
    page.search_btn.click()
    qtbot.waitUntil(lambda: page.search_btn.isEnabled(), timeout=2000)


def _walk_to_review(qtbot, wizard, place=None):
    _fill_basic(wizard)
    wizard.next()
    wizard._date_page.calendar.setSelectedDate(QDate(1990, 6, 15))
    wizard._date_page.time_edit.setTime(QTime(8, 5))
    wizard.next()
    _search(qtbot, wizard)
    wizard.next()
    wizard.next()
    assert wizard.currentPage() is wizard._review_page


# ── Basic info ────────────────────────────────────────────────────────────────


def test_basic_page_needs_name_and_free_username(wizard):
    page = wizard._info_page
    assert not page.isComplete()
    _fill_basic(wizard, name="   ")
    assert not page.isComplete()
    _fill_basic(wizard)
    assert page.isComplete()
    assert page.username_status.text() == "Available"


def test_taken_username_blocks_the_page(wizard, mock_api):
    mock_api["get_user_by_username"].return_value = {"user_id": "someone"}
    _fill_basic(wizard)
    assert not wizard._info_page.isComplete()
    assert wizard._info_page.username_status.text() == "Username already taken"


def test_username_check_failure_does_not_crash(wizard, mock_api):
    # The check runs on every keystroke; if the backend is unreachable the
    # exception must not escape the slot (PyQt6 aborts the app on that).
    mock_api["get_user_by_username"].side_effect = httpx.ConnectError("refused")
    _fill_basic(wizard)
    assert not wizard._info_page.isComplete()
    assert "check" in wizard._info_page.username_status.text().lower()


# ── Birth date ────────────────────────────────────────────────────────────────


def test_birth_datetime_is_zero_padded_iso(wizard):
    page = wizard._date_page
    page.calendar.setSelectedDate(QDate(987, 3, 4))
    page.time_edit.setTime(QTime(7, 9))
    assert page.birth_datetime_str() == "0987-03-04T07:09:00"


# ── Location ──────────────────────────────────────────────────────────────────


def test_location_search_fills_coordinates_and_timezone(qtbot, wizard):
    _search(qtbot, wizard)
    page = wizard._location_page
    assert (page._lat, page._lon) == (41.88, -87.63)
    assert page._tz == "America/Chicago"
    assert page.isComplete()


def test_location_not_found(qtbot, wizard, mock_api):
    mock_api["geocode"].return_value = None
    _search(qtbot, wizard, "Nowhereville")
    assert "not found" in wizard._location_page.result_label.text()
    assert not wizard._location_page.isComplete()


def test_location_search_error_reenables_the_button(qtbot, wizard, mock_api):
    mock_api["geocode"].side_effect = RuntimeError("geocoder down")
    _search(qtbot, wizard)
    assert "geocoder down" in wizard._location_page.result_label.text()
    assert not wizard._location_page.isComplete()


def test_blank_search_does_nothing(wizard, mock_api):
    wizard._location_page.search_btn.click()
    mock_api["geocode"].assert_not_called()


# ── House system ──────────────────────────────────────────────────────────────


def test_placidus_blocked_for_polar_birthplace(qtbot, wizard, mock_api):
    mock_api["geocode"].return_value = TROMSO
    _search(qtbot, wizard, "Tromsø")
    house = wizard._house_page
    house.initializePage()
    assert not house.isComplete()
    assert "Whole Sign" in house._error_label.text()

    house._whole_sign_rb.setChecked(True)
    assert house.isComplete()
    assert house._error_label.text() == ""


# ── Finish ────────────────────────────────────────────────────────────────────


def test_finish_creates_profile_and_chart(qtbot, wizard, mock_api):
    _walk_to_review(qtbot, wizard)
    assert "Ada Lovelace" in wizard._review_page.summary.text()
    assert "America/Chicago" in wizard._review_page.summary.text()

    with qtbot.waitSignal(wizard.accepted, timeout=2000):
        _finish(wizard).click()

    assert wizard.created_user_id == "new-user"
    mock_api["submit_user_data"].assert_called_once_with(
        {
            "name": "Ada Lovelace",
            "username": "ada",
            "birth_datetime": "1990-06-15T08:05:00",
            "birth_timezone": "America/Chicago",
            "birth_location": "Chicago, Cook County, Illinois",
            "birth_lat": 41.88,
            "birth_lon": -87.63,
            "house_system": "placidus",
        }
    )
    mock_api["calculate_natal_chart"].assert_called_once_with("new-user")


def test_create_failure_shows_error_and_allows_retry(qtbot, wizard, mock_api):
    _walk_to_review(qtbot, wizard)
    mock_api["submit_user_data"].side_effect = RuntimeError("backend exploded")

    _finish(wizard).click()
    qtbot.waitUntil(lambda: _finish(wizard).isEnabled(), timeout=2000)

    assert wizard.errors and "backend exploded" in wizard.errors[0]
    assert _finish(wizard).text() == "Finish"
    assert wizard.created_user_id is None
    assert wizard.isVisible()


def test_retry_after_chart_failure_does_not_create_the_profile_twice(qtbot, wizard, mock_api):
    # The profile is created, then the chart calculation fails. Retrying must
    # only redo the chart: submitting again would get a 409 "Username already
    # exists" and leave the user stuck with a chartless profile.
    _walk_to_review(qtbot, wizard)
    mock_api["calculate_natal_chart"].side_effect = [RuntimeError("ephemeris missing"), None]

    _finish(wizard).click()
    qtbot.waitUntil(lambda: _finish(wizard).isEnabled(), timeout=2000)
    assert "ephemeris missing" in wizard.errors[0]

    with qtbot.waitSignal(wizard.accepted, timeout=2000):
        _finish(wizard).click()

    assert mock_api["submit_user_data"].call_count == 1
    assert mock_api["calculate_natal_chart"].call_count == 2
    assert wizard.created_user_id == "new-user"


def test_retry_with_changed_details_replaces_the_half_made_profile(qtbot, wizard, mock_api):
    _walk_to_review(qtbot, wizard)
    mock_api["submit_user_data"].side_effect = [{"user_id": "first"}, {"user_id": "second"}]
    mock_api["calculate_natal_chart"].side_effect = [RuntimeError("ephemeris missing"), None]

    _finish(wizard).click()
    qtbot.waitUntil(lambda: _finish(wizard).isEnabled(), timeout=2000)

    # Back to the date page to fix the birth time, then forward again.
    for _ in range(3):
        wizard.back()
    wizard._date_page.time_edit.setTime(QTime(20, 30))
    for _ in range(3):
        wizard.next()

    with qtbot.waitSignal(wizard.accepted, timeout=2000):
        _finish(wizard).click()

    mock_api["delete_user"].assert_called_once_with("first")
    assert mock_api["submit_user_data"].call_args.args[0]["birth_datetime"].endswith("T20:30:00")
    assert wizard.created_user_id == "second"
