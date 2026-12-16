import json

import pytest

from app.frontend.models.chart_model import (
    ChartData,
    PlanetPosition,
    Transit,
    TransitData,
)
from app.frontend.models.user_model import UserDetail
from app.frontend.services.llm_client import (
    _moon_phase,
    _strip_think,
    build_consult_payload,
    trim_to_last_sentence,
)


def test_already_ends_cleanly_is_unchanged():
    assert trim_to_last_sentence("All done here.") == "All done here."
    assert trim_to_last_sentence("Really?") == "Really?"
    assert trim_to_last_sentence("Wow!") == "Wow!"


def test_trailing_whitespace_stripped():
    assert trim_to_last_sentence("Done.   \n") == "Done."


def test_mid_sentence_cutoff_trimmed_back():
    # Only the period is a sentence end; the trailing fragment is dropped.
    text = "Saturn is testing you right now. The pressure eases by winter though, so han"
    assert trim_to_last_sentence(text) == "Saturn is testing you right now."


def test_no_sentence_boundary_returned_as_is():
    # A single unfinished clause with no punctuation can't be trimmed sensibly.
    assert trim_to_last_sentence("this got cut off immediately") == "this got cut off immediately"


def test_empty_string():
    assert trim_to_last_sentence("") == ""
    assert trim_to_last_sentence("   ") == ""


def test_ellipsis_counts_as_sentence_end():
    assert trim_to_last_sentence("Let me think…") == "Let me think…"


# ── Moon phase boundaries ──────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "angle, phase",
    [
        (0.0, "new moon"),
        (44.99, "new moon"),
        (45.0, "waxing crescent"),  # each boundary starts the next phase
        (90.0, "first quarter"),
        (180.0, "full moon"),
        (314.99, "last quarter"),
        (315.0, "waning crescent"),
        (359.99, "waning crescent"),
    ],
)
def test_moon_phase_boundaries(angle, phase):
    assert _moon_phase(100.0, (100.0 + angle) % 360) == phase


# ── <think> stripping ──────────────────────────────────────────────────────────


def test_strip_think_drops_block_and_the_newlines_after_it():
    assert "".join(_strip_think(["<think>reasoning</think>\n\nHello."])) == "Hello."


def test_strip_think_handles_tags_split_across_chunks():
    chunks = ["Hi <think>hidden", " still hidden</think>\n", "there."]
    assert "".join(_strip_think(chunks)) == "Hi there."


# ── Consult payload: which transits go to the model ────────────────────────────


def _transit(planet, category, score):
    pos = PlanetPosition(longitude=10.0, sign="Aries", degree=10.0)
    return Transit(planet, "Sun", "conjunction", 1.0, pos, pos, peak_score=score, category=category)


def test_payload_includes_major_notable_minor_but_not_background():
    user = UserDetail("u1", "jdoe", "J", "1990-01-01T12:00:00", "UTC", "X", 0.0, 0.0)
    natal = ChartData("u1", "tropical", {}, "2026-01-01", house_cusps=[i * 30.0 for i in range(12)])
    transits = TransitData(
        "2026-01-01",
        [
            _transit("Saturn", "major", 0.9),
            _transit("Jupiter", "notable", 0.6),
            _transit("Mars", "minor", 0.3),
            _transit("Venus", "background", 0.1),
        ],
    )
    payload = json.loads(build_consult_payload(user, natal, transits, [], "today"))
    assert [t["transit_planet"] for t in payload["transits"]] == ["Saturn", "Jupiter", "Mars"]
