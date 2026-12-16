"""Version parsing and the "behind latest release?" decision in the updater.

A wrong answer here either hides real updates or, worse, offers the running
version to itself on every launch (an update loop), so the comparison is
pinned at its edges.
"""
import pytest

from app.frontend import updater


@pytest.mark.parametrize("tag, expected", [
    ("v1.2.3", (1, 2, 3)),
    ("1.2.3", (1, 2, 3)),
    ("V0.2.0", (0, 2, 0)),
    ("v0.2.0-3-gabc123", (0, 2, 0)),   # git describe suffix is ignored
    ("v1.2", (1, 2, 0)),               # missing parts pad with 0
    ("v1", (1, 0, 0)),
    ("v1.2.3.4", (1, 2, 3)),           # extra parts dropped
    ("garbage", (0, 0, 0)),
])
def test_parse_semver(tag, expected):
    assert updater._parse_semver(tag) == expected


def _check(monkeypatch, current, latest_tag):
    monkeypatch.setattr(updater, "get_version", lambda: current)
    release = {"tag_name": latest_tag} if latest_tag else None
    monkeypatch.setattr(updater, "fetch_latest_release", lambda: release)
    return updater.check_for_update()


@pytest.mark.parametrize("current, latest, behind", [
    ("v0.2.0", "v0.2.1", True),
    ("v0.2.0", "v0.3.0", True),
    ("v0.2.0", "v1.0.0", True),
    ("v0.2.0", "v0.2.0", False),          # same version: no update loop
    ("v0.2", "v0.2.0", False),            # padding makes these equal
    ("v0.3.0", "v0.2.9", False),          # never downgrade
    ("v0.10.0", "v0.9.0", False),         # numeric, not lexicographic
    ("v0.2.0-3-gabc123", "v0.2.0", False),  # dev build ahead of its tag
])
def test_check_for_update_compares_versions(monkeypatch, current, latest, behind):
    cur, tag, release, is_behind = _check(monkeypatch, current, latest)
    assert (cur, tag, is_behind) == (current, latest, behind)
    assert release == {"tag_name": latest}


@pytest.mark.parametrize("release", [None, {}, {"tag_name": ""}])
def test_check_for_update_degrades_to_not_behind(monkeypatch, release):
    monkeypatch.setattr(updater, "get_version", lambda: "v0.2.0")
    monkeypatch.setattr(updater, "fetch_latest_release", lambda: release)
    assert updater.check_for_update() == ("v0.2.0", None, None, False)
