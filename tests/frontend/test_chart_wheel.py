"""The zodiac wheel: placement maths, glyph stacking, hit-testing and locking.

Pixels aren't compared; the wheel is rendered offscreen (grab) so it records
where it drew each glyph, and the tests then hover and click on those spots.
"""

import pytest
from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QMouseEvent

from app.frontend.models.chart_model import Aspect, ChartData, PlanetPosition, Transit, TransitData
from app.frontend.widgets import chart_wheel as cw

SIGNS = cw.SIGN_NAMES


def _pos(lon: float, retro: bool = False) -> PlanetPosition:
    return PlanetPosition(
        longitude=lon, sign=SIGNS[int(lon // 30)], degree=lon % 30, retrograde=retro
    )


NATAL = ChartData(
    user_id="u1",
    zodiac_system="tropical",
    positions={
        "Sun": _pos(84.0),
        "Moon": _pos(200.0),
        "Mercury": _pos(70.0, retro=True),
        "Venus": _pos(120.0),
        "Mars": _pos(300.0),
        "ASC": _pos(15.0),
        "DSC": _pos(195.0),
        "MC": _pos(285.0),
        "IC": _pos(105.0),
    },
    computed_at="2026-01-01T00:00:00",
    house_cusps=[15.0 + 30 * i for i in range(12)],
)
TRANSITS = ChartData(
    user_id="u1",
    zodiac_system="tropical",
    positions={"Jupiter": _pos(250.0), "Saturn": _pos(330.0)},
    computed_at="2026-12-16T00:00:00",
)
TRANSIT_ASPECTS = TransitData(
    date="2026-12-16",
    transits=[
        Transit(
            transit_planet="Saturn",
            natal_planet="Mars",
            aspect="conjunction",
            orb=1.2,
            transit_position=TRANSITS.positions["Saturn"],
            natal_position=NATAL.positions["Mars"],
            category="major",
        ),
        Transit(
            transit_planet="Jupiter",
            natal_planet="MC",
            aspect="square",
            orb=3.0,
            transit_position=TRANSITS.positions["Jupiter"],
            natal_position=NATAL.positions["MC"],
        ),
    ],
)


@pytest.fixture
def wheel(qtbot):
    w = cw.ZodiacWheel()
    qtbot.addWidget(w)
    w.resize(800, 800)
    w.set_chart(NATAL)
    w.set_transits(TRANSITS)
    w.set_sky_aspects([Aspect("Jupiter", "Saturn", "sextile", 2.0)])
    w.grab()  # paint once so glyph positions are recorded
    return w


def _move(wheel, xy):
    pos = QPointF(*xy)
    ev = QMouseEvent(
        QMouseEvent.Type.MouseMove,
        pos,
        wheel.mapToGlobal(pos),
        Qt.MouseButton.NoButton,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
    )
    wheel.mouseMoveEvent(ev)


def _click(wheel, xy):
    pos = QPointF(*xy)
    ev = QMouseEvent(
        QMouseEvent.Type.MouseButtonPress,
        pos,
        wheel.mapToGlobal(pos),
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    wheel.mousePressEvent(ev)


EMPTY_SPOT = (3, 3)  # the corner, outside every ring


# ── Placement maths ───────────────────────────────────────────────────────────


def test_angle_to_xy_puts_the_ascendant_at_nine_o_clock():
    asc = 15.0
    x, y = cw._angle_to_xy(0, 0, 100, asc, offset_deg=90 + asc)
    assert (round(x, 6), round(y, 6)) == (-100, 0)
    # 90° further along the zodiac is the IC side, at the bottom of the screen
    x, y = cw._angle_to_xy(0, 0, 100, asc + 90, offset_deg=90 + asc)
    assert (round(x, 6), round(y, 6)) == (0, 100)


def test_ascendant_is_drawn_left_of_centre(wheel):
    x, y = wheel._planet_positions["ASC"]
    assert x < wheel.width() / 2 - 100
    assert abs(y - wheel.height() / 2) < 30


def _radii(lons, **kw):
    positions = {f"P{i}": _pos(lon) for i, lon in enumerate(lons)}
    args = dict(radius_natal=100, radius_inner=50, radius_zodiac_inner=150, stack_step=10)
    args.update(kw)
    return cw._assign_radii(positions, **args)


def test_isolated_planets_sit_on_the_middle_ring():
    assert set(_radii([10, 100, 200, 300]).values()) == {100}


def test_conjunct_planets_zigzag_out_and_in():
    assert _radii([10, 11, 12, 13, 14]) == {"P0": 100, "P1": 110, "P2": 90, "P3": 120, "P4": 80}


def test_stacking_is_clamped_to_the_zone():
    radii = _radii([10, 11, 12, 13, 14], stack_step=40)
    assert min(radii.values()) == 50 and max(radii.values()) == 150


def test_conjunction_across_zero_aries_is_stacked():
    # 359° and 1° are 2° apart; without wrapping they'd both sit on the middle
    # ring and their glyphs would overlap.
    radii = _radii([359.0, 1.0, 180.0])
    assert radii["P0"] != radii["P1"]
    assert radii["P2"] == 100


# ── Rendering ─────────────────────────────────────────────────────────────────

CHECKBOXES = [
    "_cb_natal",
    "_cb_natal_aspects",
    "_cb_transits",
    "_cb_transit_aspects",
    "_cb_sky_aspects",
    "_cb_labels",
    "_cb_houses",
    "_cb_angles",
]


# Every layer on, every layer off, and each layer alone off.
LAYER_STATES = [dict.fromkeys(CHECKBOXES, True), dict.fromkeys(CHECKBOXES, False)] + [
    {cb: cb != off for cb in CHECKBOXES} for off in CHECKBOXES
]


@pytest.mark.parametrize("hover", ["", "Mars", "MC"])
@pytest.mark.parametrize("states", LAYER_STATES)
def test_renders_with_any_layers_and_hover(qtbot, states, hover):
    w = cw.ZodiacWheel()
    qtbot.addWidget(w)
    w.resize(500, 500)
    w.set_chart(NATAL)
    w.set_transits(TRANSITS)
    w.set_transit_aspects(TRANSIT_ASPECTS)
    w.set_sky_aspects([Aspect("Jupiter", "Saturn", "sextile", 2.0)])
    for name, on in states.items():
        getattr(w, name).setChecked(on)
    w._hovered = hover
    w._hovered_transit = "Saturn" if hover else ""
    assert not w.grab().isNull()


@pytest.mark.parametrize("size", [cw.WHEEL_MIN_SIZE, 300, 2000])
def test_renders_empty_and_at_any_size(qtbot, size):
    w = cw.ZodiacWheel()
    qtbot.addWidget(w)
    w.resize(size, size)
    assert not w.grab().isNull()
    w.set_chart(ChartData("u", "tropical", {}, "x"))  # no ASC, no cusps
    assert not w.grab().isNull()


def test_glyphs_scale_down_on_a_small_wheel(qtbot, wheel):
    big = wheel._scale
    wheel.resize(cw.WHEEL_MIN_SIZE, cw.WHEEL_MIN_SIZE)
    wheel.grab()
    assert wheel._scale < big
    assert wheel._scale >= cw.SCALE_MIN


# ── Hover and lock ────────────────────────────────────────────────────────────


def test_hovering_a_planet_emits_once(qtbot, wheel):
    seen = []
    wheel.planet_hovered.connect(seen.append)
    _move(wheel, wheel._planet_positions["Venus"])
    _move(wheel, wheel._planet_positions["Venus"])
    _move(wheel, EMPTY_SPOT)
    assert seen == ["Venus", ""]


def test_hovering_a_transit_and_a_sign(qtbot, wheel):
    transits, signs = [], []
    wheel.transit_hovered.connect(transits.append)
    wheel.sign_hovered.connect(signs.append)
    _move(wheel, wheel._transit_positions["Saturn"])
    _move(wheel, wheel._sign_positions["Leo"])
    assert transits == ["Saturn", ""]
    assert signs == ["Leo"]


def test_hovering_a_sign_spotlights_its_occupants(wheel):
    _move(wheel, wheel._sign_positions["Gemini"])
    st = wheel._compute_paint_state()
    assert st.spotlight_active
    assert st.spotlit_natals == {"Sun", "Mercury"}  # 84° and 70°; ASC (15°) excluded


def test_click_locks_and_click_again_unlocks(qtbot, wheel):
    locks = []
    wheel.planet_locked.connect(locks.append)
    _click(wheel, wheel._planet_positions["Moon"])
    _click(wheel, wheel._planet_positions["Moon"])
    assert locks == ["Moon", ""]


def test_locking_a_transit_releases_the_natal_lock(qtbot, wheel):
    natal, transit = [], []
    wheel.planet_locked.connect(natal.append)
    wheel.transit_locked.connect(transit.append)
    _click(wheel, wheel._planet_positions["Moon"])
    _click(wheel, wheel._transit_positions["Jupiter"])
    assert wheel._locked == "" and wheel._locked_transit == "Jupiter"
    _click(wheel, EMPTY_SPOT)
    assert natal[-1] == "" and transit[-1] == ""


def test_lock_overrides_hover_and_suppresses_spotlight(wheel):
    _click(wheel, wheel._planet_positions["Mars"])
    _move(wheel, wheel._sign_positions["Gemini"])
    st = wheel._compute_paint_state()
    assert st.eff_hov == "Mars"
    assert not st.spotlight_active


def test_external_transit_hover_is_ignored_while_a_transit_is_locked(qtbot, wheel):
    wheel.set_external_transit_hover("Saturn")
    assert wheel.hovered_transit == "Saturn"
    _click(wheel, wheel._transit_positions["Jupiter"])
    wheel.set_external_transit_hover("Saturn")
    assert wheel._locked_transit == "Jupiter"


def test_right_click_does_nothing(wheel):
    pos = QPointF(*wheel._planet_positions["Moon"])
    ev = QMouseEvent(
        QMouseEvent.Type.MouseButtonPress,
        pos,
        wheel.mapToGlobal(pos),
        Qt.MouseButton.RightButton,
        Qt.MouseButton.RightButton,
        Qt.KeyboardModifier.NoModifier,
    )
    wheel.mousePressEvent(ev)
    assert wheel._locked == ""


# ── Hidden layers can't be hovered or clicked ─────────────────────────────────


def test_hidden_transits_cannot_be_hovered_or_locked(qtbot, wheel):
    spot = wheel._transit_positions["Saturn"]
    wheel._cb_transits.setChecked(False)
    wheel.grab()
    seen = []
    wheel.transit_hovered.connect(seen.append)
    _move(wheel, spot)
    _click(wheel, spot)
    assert seen == []
    assert wheel._locked_transit == ""


def test_hidden_houses_cannot_be_hovered(qtbot, wheel):
    spot = wheel._house_positions[1]
    wheel._cb_houses.setChecked(False)
    wheel.grab()
    seen = []
    wheel.house_hovered.connect(seen.append)
    _move(wheel, spot)
    assert seen == []


def test_hidden_natal_planets_cannot_be_hovered(qtbot, wheel):
    spot = wheel._planet_positions["Venus"]
    wheel._cb_natal.setChecked(False)
    wheel.grab()
    seen = []
    wheel.planet_hovered.connect(seen.append)
    _move(wheel, spot)
    assert seen == []


def test_clearing_the_chart_clears_hit_targets(qtbot, wheel):
    spot = wheel._transit_positions["Saturn"]
    wheel.set_transits(None)
    wheel.grab()
    _move(wheel, spot)
    assert wheel.hovered_transit == ""
