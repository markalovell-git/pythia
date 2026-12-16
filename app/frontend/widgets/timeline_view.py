import math
from datetime import date

from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QLabel, QSizePolicy, QVBoxLayout, QWidget

# Spiral geometry, as fractions of half the widget's shorter side.
_R_START = 0.08  # radius where the first year begins (keeps it off the exact centre)
_R_END = 0.90  # radius where the current year ends
_POINTS_PER_LOOP = 180

_COLOR_BG = QColor("#0d0d1a")
_COLOR_SPIRAL = QColor("#4a4a8a")
_COLOR_DOT = QColor("#aaaaff")
_COLOR_LABEL = QColor("#7070aa")
_DOT_RADIUS = 2.5


def years_since(d: date, first_year: int) -> float:
    """Position along the spiral, in years since 1 January of first_year.

    The fractional part is how far through its own year the day falls, so the
    same calendar day lands at the same angle on every loop.
    """
    year_start = date(d.year, 1, 1)
    days_in_year = (date(d.year + 1, 1, 1) - year_start).days
    return (d.year - first_year) + (d - year_start).days / days_in_year


def parse_dates(values: set[str]) -> list[date]:
    """ISO "YYYY-MM-DD" strings to dates, skipping anything unparseable."""
    out = []
    for v in values:
        try:
            out.append(date.fromisoformat(v))
        except (TypeError, ValueError):
            continue
    return sorted(out)


class _SpiralCanvas(QWidget):
    """One loop per year, from the first diary year (centre) out to this year.

    Each loop starts at the top (1 January) and runs clockwise; each day with
    at least one diary entry is a dot.
    """

    def __init__(self, parent=None, today: date | None = None):
        super().__init__(parent)
        self._dates: list[date] = []
        self._today = today  # fixed "now" for tests; None means date.today()
        self.setMinimumSize(400, 400)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_dates(self, dates: set[str]):
        self._dates = parse_dates(dates)
        self.update()

    # ── Geometry ───────────────────────────────────────────────────────────

    def _span(self) -> tuple[int, int]:
        """(first_year, loops). Covers every entry and the current year."""
        today = self._today or date.today()
        if not self._dates:
            return today.year, 1
        first = min(self._dates[0].year, today.year)
        last = max(self._dates[-1].year, today.year)
        return first, last - first + 1

    def point_for(self, t: float, loops: int) -> QPointF:
        """Widget coordinates for t years along a spiral of `loops` years."""
        half = min(self.width(), self.height()) / 2
        r = half * (_R_START + (_R_END - _R_START) * (t / loops))
        angle = 2 * math.pi * t - math.pi / 2  # t=0 at the top, clockwise
        return QPointF(
            self.width() / 2 + r * math.cos(angle), self.height() / 2 + r * math.sin(angle)
        )

    def dot_position(self, d: date) -> QPointF:
        first, loops = self._span()
        return self.point_for(years_since(d, first), loops)

    # ── Painting ───────────────────────────────────────────────────────────

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), _COLOR_BG)
        first, loops = self._span()

        path = QPainterPath(self.point_for(0, loops))
        steps = loops * _POINTS_PER_LOOP
        for i in range(1, steps + 1):
            path.lineTo(self.point_for(i / _POINTS_PER_LOOP, loops))
        painter.setPen(QPen(_COLOR_SPIRAL, 1))
        painter.drawPath(path)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(_COLOR_DOT))
        for d in self._dates:
            painter.drawEllipse(self.dot_position(d), _DOT_RADIUS, _DOT_RADIUS)

        # Year labels where each loop starts (the top), drawn last on a dark
        # backing so dots and lines never cover them. Every year when there
        # are few; otherwise first, last and every 5th, to stay legible.
        metrics = painter.fontMetrics()
        for k in range(loops):
            year = first + k
            if loops > 12 and k not in (0, loops - 1):
                # Every 5th year, but not crowding the first or last label.
                if year % 5 or k < 3 or loops - 1 - k < 3:
                    continue
            p = self.point_for(k, loops)
            box = metrics.boundingRect(str(year)).adjusted(-3, -1, 3, 1)
            box.moveCenter(QPointF(p.x() + box.width() / 2 + 4, p.y()).toPoint())
            painter.fillRect(box, _COLOR_BG)
            painter.setPen(_COLOR_LABEL)
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, str(year))

        painter.setPen(_COLOR_LABEL)
        if self._dates:
            summary = (
                f"{first}–{first + loops - 1} · {len(self._dates)} "
                f"day{'s' if len(self._dates) != 1 else ''} with diary entries"
            )
        else:
            summary = "No diary entries yet"
        painter.drawText(
            self.rect().adjusted(0, 0, 0, -8),
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom,
            summary,
        )


class TimelineView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._user_id: str | None = None
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        title = QLabel("Timeline")
        title.setStyleSheet("font-size: 18px; font-weight: bold;")
        layout.addWidget(title)

        self.canvas = _SpiralCanvas()
        layout.addWidget(self.canvas)

    def load(self, user_id: str):
        self._user_id = user_id
        from app.frontend.models import diary_model
        from app.frontend.workers.api_worker import ApiWorker

        worker = ApiWorker(diary_model.dates_with_entries, user_id)
        worker.result.connect(self.canvas.set_dates)
        worker.start()
