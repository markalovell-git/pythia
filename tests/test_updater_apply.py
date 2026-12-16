"""apply_update: download the new AppImage and swap it in place.

No network and no real AppImage: httpx.stream is patched to serve canned
responses through httpx.MockTransport, and runtime.appimage_path points at a
fake image in tmp_path. Every failure case must leave the running image
untouched and no partial download behind.
"""

import contextlib
import os
import stat

import httpx
import pytest

from app.frontend import updater

ASSET_URL = "https://github.com/o/r/releases/download/v9.9.9/Pythia-x86_64.AppImage"
OLD = b"old appimage bytes"
NEW = b"new appimage bytes " * 1000
NEW_SIZE = len(NEW)


def _release(size=NEW_SIZE, name="Pythia-x86_64.AppImage", url=ASSET_URL):
    return {
        "tag_name": "v9.9.9",
        "assets": [{"name": name, "browser_download_url": url, "size": size}],
    }


@pytest.fixture
def appimage(tmp_path, monkeypatch):
    target = tmp_path / "Pythia-x86_64.AppImage"
    target.write_bytes(OLD)
    target.chmod(0o755)
    monkeypatch.setattr(updater.runtime, "appimage_path", lambda: target)
    return target


@pytest.fixture
def serve(monkeypatch):
    """serve(handler): route apply_update's download through handler."""
    requests = []

    def install(handler):
        def recording(request):
            requests.append(request)
            return handler(request)

        @contextlib.contextmanager
        def fake_stream(method, url, **kwargs):
            with httpx.Client(transport=httpx.MockTransport(recording)) as client:
                with client.stream(method, url, **kwargs) as response:
                    yield response

        monkeypatch.setattr(updater.httpx, "stream", fake_stream)
        return requests

    return install


def _leftovers(target):
    return sorted(p.name for p in target.parent.iterdir() if p != target)


# ── Success ────────────────────────────────────────────────────────────────────


def test_installs_new_image_keeps_backup_and_is_executable(appimage, serve):
    serve(lambda request: httpx.Response(200, content=NEW))

    assert updater.apply_update(_release()) == (True, "Update installed.")

    assert appimage.read_bytes() == NEW
    assert stat.S_IMODE(appimage.stat().st_mode) == 0o755
    assert appimage.with_name(appimage.name + ".bak").read_bytes() == OLD
    assert _leftovers(appimage) == [appimage.name + ".bak"]  # no .new left


def test_follows_github_redirect_to_the_download_host(appimage, serve):
    def handler(request):
        if request.url.host == "github.com":
            return httpx.Response(302, headers={"Location": "https://objects.example/blob"})
        return httpx.Response(200, content=NEW)

    requests = serve(handler)
    assert updater.apply_update(_release())[0] is True
    assert [r.url.host for r in requests] == ["github.com", "objects.example"]
    assert appimage.read_bytes() == NEW


def test_failed_backup_does_not_block_the_update(appimage, serve, monkeypatch):
    serve(lambda request: httpx.Response(200, content=NEW))

    def no_space(*args, **kwargs):
        raise OSError("No space left on device")

    monkeypatch.setattr(updater.shutil, "copy2", no_space)
    assert updater.apply_update(_release())[0] is True
    assert appimage.read_bytes() == NEW


# ── Refusals before any download ───────────────────────────────────────────────


def test_not_running_as_appimage(monkeypatch, serve):
    requests = serve(lambda request: httpx.Response(200, content=NEW))
    monkeypatch.setattr(updater.runtime, "appimage_path", lambda: None)
    assert updater.apply_update(_release()) == (False, "Not running as an AppImage.")
    assert requests == []


@pytest.mark.parametrize(
    "release",
    [
        {"tag_name": "v9.9.9", "assets": []},
        _release(name="Pythia-aarch64.AppImage"),
        _release(url=None),
    ],
)
def test_release_without_our_asset_is_refused(appimage, serve, release):
    requests = serve(lambda request: httpx.Response(200, content=NEW))
    ok, message = updater.apply_update(release)
    assert not ok and "Pythia-x86_64.AppImage" in message
    assert requests == []
    assert appimage.read_bytes() == OLD


# ── Failures during download: running image untouched, nothing left behind ─────


class _DropsMidway(httpx.SyncByteStream):
    def __iter__(self):
        yield NEW[:1000]
        raise httpx.ReadError("connection reset")


@pytest.mark.parametrize(
    "response, error",
    [
        (lambda: httpx.Response(200, content=NEW[:-10]), "size mismatch"),  # truncated
        (lambda: httpx.Response(200, content=NEW + b"x"), "size mismatch"),  # too long
        (lambda: httpx.Response(404), "404"),
        (lambda: httpx.Response(200, stream=_DropsMidway()), "connection reset"),
    ],
)
def test_failed_download_leaves_running_image_untouched(appimage, serve, response, error):
    serve(lambda request: response())

    ok, message = updater.apply_update(_release())

    assert not ok and error in message
    assert appimage.read_bytes() == OLD
    assert os.access(appimage, os.X_OK)
    assert _leftovers(appimage) == []  # no .new, and no .bak either
