from PyQt6.QtCore import QDate, QTime
from PyQt6.QtWidgets import (
    QAbstractButton,
    QButtonGroup,
    QCalendarWidget,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QTimeEdit,
    QVBoxLayout,
    QWizard,
    QWizardPage,
)

from app.common.constants import (
    HOUSE_SYSTEM_LABELS,
    PLACIDUS_MAX_LATITUDE,
    placidus_latitude_error,
)
from app.common.logging_config import get_logger
from app.common.timezones import timezone_at
from app.frontend import api_client
from app.frontend.models import user_model
from app.frontend.workers.api_worker import ApiWorker

log = get_logger(__name__)


def _wizard(page: QWizardPage) -> "AccountWizard":
    """The page's AccountWizard (pages are only ever added to one)."""
    w = page.wizard()
    assert isinstance(w, AccountWizard)
    return w


class _BasicInfoPage(QWizardPage):
    def __init__(self):
        super().__init__()
        self.setTitle("Basic Information")
        self._username_available = False
        layout = QFormLayout(self)

        self.name_edit = QLineEdit()
        self.username_edit = QLineEdit()
        self.username_status = QLabel()

        layout.addRow("Full name:", self.name_edit)
        layout.addRow("Username:", self.username_edit)
        layout.addRow("", self.username_status)

        self.name_edit.textChanged.connect(lambda _: self.completeChanged.emit())
        self.username_edit.textChanged.connect(self._check_username)

        self.registerField("name*", self.name_edit)
        self.registerField("username*", self.username_edit)

    def _check_username(self, text: str):
        if not text:
            self._username_available = False
            self.username_status.setText("")
            self.completeChanged.emit()
            return
        try:
            taken = user_model.username_exists(text)
        except Exception as e:  # an exception escaping a Qt slot aborts the app
            log.warning("username check failed: %s", e)
            self._username_available = False
            self.username_status.setText("Couldn't check the username; is the backend running?")
            self.username_status.setStyleSheet("color: red;")
            self.completeChanged.emit()
            return
        self._username_available = not taken
        if taken:
            self.username_status.setText("Username already taken")
            self.username_status.setStyleSheet("color: red;")
        else:
            self.username_status.setText("Available")
            self.username_status.setStyleSheet("color: green;")
        self.completeChanged.emit()

    def isComplete(self) -> bool:
        return (
            bool(self.name_edit.text().strip())
            and bool(self.username_edit.text().strip())
            and self._username_available
        )


class _BirthDatePage(QWizardPage):
    def __init__(self):
        super().__init__()
        self.setTitle("Date & Time of Birth")
        layout = QVBoxLayout(self)

        layout.addWidget(QLabel("Select your birth date:"))
        self.calendar = QCalendarWidget()
        self.calendar.setSelectedDate(QDate(1990, 1, 1))
        layout.addWidget(self.calendar)

        time_row = QHBoxLayout()
        time_row.addWidget(QLabel("Birth time:"))
        self.time_edit = QTimeEdit(QTime(12, 0))
        self.time_edit.setDisplayFormat("HH:mm")
        time_row.addWidget(self.time_edit)
        time_row.addStretch()
        layout.addLayout(time_row)

    def birth_datetime_str(self) -> str:
        d = self.calendar.selectedDate()
        t = self.time_edit.time()
        return f"{d.year():04d}-{d.month():02d}-{d.day():02d}T{t.hour():02d}:{t.minute():02d}:00"


class _LocationPage(QWizardPage):
    _coords: tuple[float, float] | None = None

    def __init__(self):
        super().__init__()
        self.setTitle("Birth Location")
        layout = QVBoxLayout(self)

        search_row = QHBoxLayout()
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("e.g. Chicago, IL")
        self.search_btn = QPushButton("Search")
        self.search_btn.clicked.connect(self._on_search)
        search_row.addWidget(self.search_edit)
        search_row.addWidget(self.search_btn)
        layout.addLayout(search_row)

        self.result_label = QLabel("")
        self.result_label.setWordWrap(True)
        layout.addWidget(self.result_label)

        self.tz_label = QLabel("Timezone: —")
        layout.addWidget(self.tz_label)

        self._location_str = ""
        self._lat = 0.0
        self._lon = 0.0
        self._tz = ""
        self._geocode_worker: ApiWorker | None = None

    def _on_search(self):
        query = self.search_edit.text().strip()
        if not query:
            return
        if self._geocode_worker is not None:
            self._geocode_worker.cancel()
        self.search_btn.setEnabled(False)
        self.result_label.setText("Searching…")
        self.result_label.setStyleSheet("color: #888;")
        self._geocode_worker = ApiWorker(api_client.geocode, query)
        self._geocode_worker.result.connect(self._on_geocode_result)
        self._geocode_worker.error.connect(self._on_geocode_error)
        self._geocode_worker.start()

    def _on_geocode_result(self, result):
        self.search_btn.setEnabled(True)
        if not result:
            self.result_label.setText("Location not found. Try a different search.")
            self.result_label.setStyleSheet("color: red;")
            return
        self._location_str = result["display_name"]
        self._lat = float(result["lat"])
        self._lon = float(result["lon"])
        tz = timezone_at(self._lat, self._lon)
        self._tz = tz or ""
        self.result_label.setText(f"Found: {self._location_str}")
        self.result_label.setStyleSheet("color: green;")
        self.tz_label.setText(f"Timezone: {self._tz or '(unknown — enter manually)'}")
        self.completeChanged.emit()

    def _on_geocode_error(self, msg: str):
        self.search_btn.setEnabled(True)
        self.result_label.setText(f"Search failed: {msg}")
        self.result_label.setStyleSheet("color: red;")

    def isComplete(self) -> bool:
        return bool(self._location_str) and bool(self._tz)


class _HouseSystemPage(QWizardPage):
    def __init__(self):
        super().__init__()
        self.setTitle("House System")
        layout = QVBoxLayout(self)

        intro = QLabel(
            "Choose how the chart divides into houses. You can change this later in Settings."
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)

        self._group = QButtonGroup(self)
        self._placidus_rb = QRadioButton(HOUSE_SYSTEM_LABELS["placidus"])
        self._whole_sign_rb = QRadioButton(HOUSE_SYSTEM_LABELS["whole_sign"])
        self._placidus_rb.setChecked(True)
        self._group.addButton(self._placidus_rb)
        self._group.addButton(self._whole_sign_rb)

        layout.addWidget(self._placidus_rb)
        placidus_desc = QLabel(
            "    Time-based division of the diurnal arcs. The standard modern Western system.\n"
            f"    Undefined above ~{PLACIDUS_MAX_LATITUDE}° latitude (Arctic/Antarctic)."
        )
        placidus_desc.setStyleSheet("color: #888;")
        layout.addWidget(placidus_desc)

        layout.addSpacing(8)
        layout.addWidget(self._whole_sign_rb)
        whole_sign_desc = QLabel(
            "    Each zodiac sign is one house. The traditional Hellenistic system.\n"
            "    Works at any latitude."
        )
        whole_sign_desc.setStyleSheet("color: #888;")
        layout.addWidget(whole_sign_desc)

        self._error_label = QLabel("")
        self._error_label.setStyleSheet("color: #c33; padding-top: 12px;")
        self._error_label.setWordWrap(True)
        layout.addWidget(self._error_label)
        layout.addStretch()

        self._placidus_rb.toggled.connect(self._refresh_error)

    def selected(self) -> str:
        return "placidus" if self._placidus_rb.isChecked() else "whole_sign"

    def initializePage(self):
        self._refresh_error()

    def _refresh_error(self):
        lat = _wizard(self)._location_page._lat
        self._error_label.setText(placidus_latitude_error(self.selected(), lat) or "")
        self.completeChanged.emit()

    def isComplete(self) -> bool:
        lat = _wizard(self)._location_page._lat
        return placidus_latitude_error(self.selected(), lat) is None


class _ReviewPage(QWizardPage):
    def __init__(self):
        super().__init__()
        self.setTitle("Review")
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        QVBoxLayout(self).addWidget(self.summary)

    def initializePage(self):
        w = _wizard(self)
        hs = w._house_page.selected()
        hs_label = HOUSE_SYSTEM_LABELS[hs]
        self.summary.setText(
            f"Name: {w.field('name')}\n"
            f"Username: {w.field('username')}\n"
            f"Birth date/time: {w._date_page.birth_datetime_str()}\n"
            f"Location: {w._location_page._location_str}\n"
            f"Timezone: {w._location_page._tz}\n"
            f"House system: {hs_label}"
        )


class AccountWizard(QWizard):
    """Multi-step profile creation wizard.

    After exec() returns Accepted, read created_user_id to get the new user's ID.
    The caller is responsible for navigating to the main window — we don't do it
    from inside accept() to avoid creating windows while a modal dialog is active.
    """

    created_user_id: str | None = None
    _pending: tuple[str, dict] | None = None  # (user_id, payload): created, chart not yet

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Create Profile — Pythia")
        self.setMinimumSize(600, 500)

        self._info_page = _BasicInfoPage()
        self._date_page = _BirthDatePage()
        self._location_page = _LocationPage()
        self._house_page = _HouseSystemPage()
        self._review_page = _ReviewPage()

        self.addPage(self._info_page)
        self.addPage(self._date_page)
        self.addPage(self._location_page)
        self.addPage(self._house_page)
        self.addPage(self._review_page)

    def accept(self):
        payload = {
            "name": self.field("name"),
            "username": self.field("username"),
            "birth_datetime": self._date_page.birth_datetime_str(),
            "birth_timezone": self._location_page._tz,
            "birth_location": self._location_page._location_str,
            "birth_lat": self._location_page._lat,
            "birth_lon": self._location_page._lon,
            "house_system": self._house_page.selected(),
        }
        btn = self._finish_button()
        btn.setEnabled(False)
        btn.setText("Creating…")
        self._create_worker = ApiWorker(self._create_profile, payload)
        self._create_worker.result.connect(self._on_create_success)
        self._create_worker.error.connect(self._on_create_error)
        self._create_worker.start()

    def _finish_button(self) -> QAbstractButton:
        btn = self.button(QWizard.WizardButton.FinishButton)
        assert btn is not None  # every QWizard has one
        return btn

    def _create_profile(self, payload: dict) -> str:
        # On a retry after the chart step failed, the profile already exists:
        # submitting it again would be refused (username taken), so only the
        # chart is redone. If the user went Back and changed their details in
        # between, the half-made profile is replaced instead.
        user_id = None
        if self._pending is not None:
            pending_id, pending_payload = self._pending
            if pending_payload == payload:
                user_id = pending_id
            else:
                log.debug("details changed since %s was created; replacing it", pending_id)
                user_model.delete_user(pending_id)
                self._pending = None
        if user_id is None:
            log.debug("creating user %s", payload.get("username"))
            user_id = user_model.create_user(payload)
            self._pending = (user_id, payload)
        log.debug("user %s, calculating chart", user_id)
        from app.frontend.models import chart_model

        chart_model.calculate_chart(user_id)
        log.debug("chart done")
        return user_id

    def _on_create_success(self, user_id: str):
        self.created_user_id = user_id
        super().accept()

    def _on_create_error(self, msg: str):
        log.error("wizard create failed: %s", msg)
        btn = self._finish_button()
        btn.setEnabled(True)
        btn.setText("Finish")
        QMessageBox.critical(self, "Error", f"Could not create profile:\n{msg}")
