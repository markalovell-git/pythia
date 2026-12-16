"""Menu launcher + icon for the AppImage build.

Every path the module writes to is redirected into tmp_path and the cache
refresh commands are recorded instead of run, so the user's real
~/.local/share is never touched.
"""

import configparser
import stat
import subprocess
from pathlib import Path

import pytest

from app.frontend import desktop_integration as di

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture
def home(tmp_path, monkeypatch):
    icon_root = tmp_path / "icons/hicolor"
    apps = tmp_path / "applications"
    icon_dir = icon_root / "scalable/apps"
    monkeypatch.setattr(di, "_ICON_ROOT", icon_root)
    monkeypatch.setattr(di, "_APPS_DIR", apps)
    monkeypatch.setattr(di, "_ICON_DIR", icon_dir)
    monkeypatch.setattr(di, "_DESKTOP_FILE", apps / "pythia.desktop")
    monkeypatch.setattr(di, "_ICON_FILE", icon_dir / "pythia.svg")
    return tmp_path


@pytest.fixture
def commands(monkeypatch):
    ran = []

    def fake_run(cmd, **kwargs):
        ran.append(cmd[0])
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(di.subprocess, "run", fake_run)
    return ran


@pytest.fixture
def appimage(tmp_path, monkeypatch):
    def use(path):
        monkeypatch.setattr(di.runtime, "appimage_path", lambda: path)
        return path

    return use


def _entry(home) -> dict:
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str
    parser.read_string((home / "applications/pythia.desktop").read_text())
    return dict(parser["Desktop Entry"])


# ── install ────────────────────────────────────────────────────────────────────


def test_install_writes_launcher_and_icon(home, commands, appimage):
    appimage(Path("/opt/apps/Pythia-x86_64.AppImage"))

    ok, message = di.install()

    assert ok, message
    entry = _entry(home)
    assert entry["Exec"] == "/opt/apps/Pythia-x86_64.AppImage"
    assert entry["Icon"] == entry["StartupWMClass"] == di.WM_CLASS
    desktop = home / "applications/pythia.desktop"
    assert stat.S_IMODE(desktop.stat().st_mode) == 0o644
    icon = home / "icons/hicolor/scalable/apps/pythia.svg"
    assert icon.read_bytes() == (REPO / "packaging/pythia.svg").read_bytes()
    assert commands == ["update-desktop-database", "gtk-update-icon-cache"]
    assert di.is_installed()


@pytest.mark.parametrize(
    "path, exec_line",
    [
        ("/home/me/My Apps/Pythia.AppImage", '"/home/me/My Apps/Pythia.AppImage"'),
        # Spec: escape for the quoted argument, then double every backslash.
        ('/home/me/a"b/Pythia.AppImage', r'"/home/me/a\\"b/Pythia.AppImage"'),
        ("/home/me/$HOME/Pythia.AppImage", r'"/home/me/\\$HOME/Pythia.AppImage"'),
        ("/home/me/a\\b/Pythia.AppImage", r'"/home/me/a\\\\b/Pythia.AppImage"'),
        ("/home/me/100%/Pythia.AppImage", "/home/me/100%%/Pythia.AppImage"),  # no quoting needed
    ],
)
def test_exec_path_is_quoted_per_desktop_entry_spec(home, commands, appimage, path, exec_line):
    # An unquoted path with a space splits into two arguments, so the launcher
    # silently fails to start the app.
    appimage(Path(path))
    di.install()
    assert _entry(home)["Exec"] == exec_line


def test_install_without_a_bundled_icon_still_adds_the_launcher(
    home, commands, appimage, monkeypatch, tmp_path
):
    appimage(Path("/opt/Pythia.AppImage"))
    monkeypatch.setattr(di.runtime, "resource_dir", lambda: tmp_path / "empty")
    assert di.install()[0]
    assert (home / "applications/pythia.desktop").exists()
    assert not (home / "icons/hicolor/scalable/apps/pythia.svg").exists()


def test_install_refused_when_not_an_appimage(home, commands, appimage):
    appimage(None)
    assert di.install() == (False, "Not running as an AppImage.")
    assert not (home / "applications").exists()
    assert commands == []


def test_install_reports_filesystem_errors(home, commands, appimage):
    appimage(Path("/opt/Pythia.AppImage"))
    (home / "applications").write_text("a file where the directory should be")
    ok, message = di.install()
    assert not ok and message


def test_missing_cache_tools_are_ignored(home, appimage, monkeypatch):
    appimage(Path("/opt/Pythia.AppImage"))

    def not_installed(cmd, **kwargs):
        raise FileNotFoundError(cmd[0])

    monkeypatch.setattr(di.subprocess, "run", not_installed)
    assert di.install()[0]


# ── uninstall ──────────────────────────────────────────────────────────────────


def test_uninstall_removes_launcher_and_icon(home, commands, appimage):
    appimage(Path("/opt/Pythia.AppImage"))
    di.install()

    assert di.uninstall()[0]

    assert not (home / "applications/pythia.desktop").exists()
    assert not (home / "icons/hicolor/scalable/apps/pythia.svg").exists()
    assert not di.is_installed()


def test_uninstall_when_not_installed_succeeds(home, commands):
    assert di.uninstall()[0]


# ── sync_exec_path ─────────────────────────────────────────────────────────────


def test_sync_repoints_a_moved_appimage(home, commands, appimage):
    appimage(Path("/old/place/Pythia.AppImage"))
    di.install()
    commands.clear()

    appimage(Path("/new/place/Pythia.AppImage"))
    di.sync_exec_path()

    assert _entry(home)["Exec"] == "/new/place/Pythia.AppImage"
    assert commands == ["update-desktop-database", "gtk-update-icon-cache"]


def test_sync_leaves_an_up_to_date_launcher_alone(home, commands, appimage):
    appimage(Path("/opt/Pythia.AppImage"))
    di.install()
    commands.clear()
    before = (home / "applications/pythia.desktop").stat().st_mtime_ns

    di.sync_exec_path()

    assert commands == []
    assert (home / "applications/pythia.desktop").stat().st_mtime_ns == before


def test_sync_does_nothing_when_not_installed(home, commands, appimage):
    appimage(Path("/opt/Pythia.AppImage"))
    di.sync_exec_path()
    assert not (home / "applications/pythia.desktop").exists()


# ── one WM class everywhere ────────────────────────────────────────────────────


def test_bundled_desktop_file_uses_the_same_wm_class():
    # The .desktop inside the AppImage, the launcher install() writes, and the
    # app_id the GUI sets (setDesktopFileName) must all agree, or the dock
    # can't tie the window to its launcher.
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str
    parser.read(REPO / "packaging/pythia.desktop")
    entry = parser["Desktop Entry"]
    assert entry["StartupWMClass"] == di.WM_CLASS
    assert entry["Icon"] == di.WM_CLASS
