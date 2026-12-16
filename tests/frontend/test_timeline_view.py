from datetime import date

import pytest
from PyQt6.QtGui import QColor

from app.frontend.widgets.timeline_view import _SpiralCanvas, parse_dates, years_since


@pytest.mark.parametrize(
    "d, expected",
    [
        (date(2020, 1, 1), 0.0),
        (date(2021, 1, 1), 1.0),
        (date(2021, 7, 2), 1.0 + 182 / 365),  # 2021 is not a leap year
        (date(2020, 7, 2), 183 / 366),  # 2020 is
    ],
)
def test_years_since(d, expected):
    assert years_since(d, 2020) == pytest.approx(expected)


def test_same_calendar_day_lands_on_same_angle_each_year():
    a = years_since(date(2021, 3, 1), 2020) % 1
    b = years_since(date(2023, 3, 1), 2020) % 1
    assert a == pytest.approx(b, abs=0.003)  # only leap-day drift


def test_parse_dates_skips_bad_values_and_sorts():
    assert parse_dates({"2024-05-01", "garbage", "2023-01-02", ""}) == [
        date(2023, 1, 2),
        date(2024, 5, 1),
    ]


@pytest.fixture
def canvas(qtbot):
    c = _SpiralCanvas(today=date(2026, 12, 16))
    qtbot.addWidget(c)
    c.resize(500, 500)
    return c


def test_span_runs_from_first_entry_to_this_year(canvas):
    canvas.set_dates({"2019-04-01", "2024-08-15"})
    assert canvas._span() == (2019, 8)


def test_span_without_entries_is_this_year(canvas):
    assert canvas._span() == (2026, 1)


def test_later_dates_sit_further_out(canvas):
    canvas.set_dates({"2019-04-01", "2024-04-01"})
    centre = (canvas.width() / 2, canvas.height() / 2)

    def dist(d):
        p = canvas.dot_position(d)
        return ((p.x() - centre[0]) ** 2 + (p.y() - centre[1]) ** 2) ** 0.5

    assert dist(date(2024, 4, 1)) > dist(date(2019, 4, 1))


def test_dot_is_painted_at_its_position(canvas):
    canvas.set_dates({"2021-10-10"})
    image = canvas.grab().toImage()
    p = canvas.dot_position(date(2021, 10, 10))
    pixel = QColor(image.pixel(round(p.x()), round(p.y())))
    assert pixel.name() == "#aaaaff"


def test_paints_with_no_dates(canvas):
    assert not canvas.grab().isNull()
