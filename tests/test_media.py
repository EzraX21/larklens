from __future__ import annotations

import io
import json
import os
import subprocess
import urllib.error
from pathlib import Path

import pytest

from larklens import media


class _FakeResponse:
    def __init__(self, *, body: bytes = b"", final_url: str | None = None) -> None:
        self._stream = io.BytesIO(body)
        self._final_url = final_url

    def read(self, size: int = -1) -> bytes:
        return self._stream.read(size)

    def geturl(self) -> str | None:
        return self._final_url

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _fake_bilibili_urlopen(request, timeout=30.0):
    url = request.full_url
    if url == "https://b23.tv/short":
        return _FakeResponse(final_url="https://www.bilibili.com/video/BV1xx411c7mD")
    if "web-interface/view" in url:
        payload = {"code": 0, "data": {"cid": 123}}
        return _FakeResponse(body=json.dumps(payload).encode("utf-8"), final_url=url)
    if "player/playurl" in url:
        payload = {"code": 0, "data": {"durl": [{"url": "https://cdn.example/video.mp4"}]}}
        return _FakeResponse(body=json.dumps(payload).encode("utf-8"), final_url=url)
    if url == "https://cdn.example/video.mp4":
        return _FakeResponse(body=b"video-bytes", final_url=url)
    raise AssertionError(f"unexpected url: {url}")


def test_download_bilibili_resolves_short_link_and_writes_file(tmp_path, monkeypatch):
    monkeypatch.setattr(media.urllib.request, "urlopen", _fake_bilibili_urlopen)
    output = media.download_bilibili("https://b23.tv/short", tmp_path)
    assert output == tmp_path / "BV1xx411c7mD.mp4"
    assert output.read_bytes() == b"video-bytes"
    assert not output.with_name(f"{output.name}.part").exists()


def test_download_with_ytdlp_ignores_existing_files(tmp_path, monkeypatch):
    dest = tmp_path / "downloads"
    dest.mkdir()
    stale = dest / "stale.mp4"
    stale.write_bytes(b"stale")
    os.utime(stale, None)

    monkeypatch.setattr(media.shutil, "which", lambda name: "/usr/bin/yt-dlp")

    def fake_run(command, **kwargs):
        template = Path(command[command.index("-o") + 1])
        output = Path(str(template).replace("%(id)s", "fresh").replace("%(ext)s", "mp4"))
        output.write_bytes(b"fresh")
        os.utime(output, (0, 0))
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr(media.subprocess, "run", fake_run)
    result = media.download_with_ytdlp("https://example.com/watch?v=1", dest)
    assert result.read_bytes() == b"fresh"
    assert result != stale


def test_cleanup_temp_audio_dirs_removes_registered_directories(tmp_path):
    directory = tmp_path / "larklens-audio-test"
    directory.mkdir()
    media._TEMP_AUDIO_DIRS.append(directory)
    media._cleanup_temp_audio_dirs()
    assert not directory.exists()
    assert media._TEMP_AUDIO_DIRS == []


def test_prepare_source_prefers_existing_local_file(tmp_path):
    local = tmp_path / "BV123411m77L_live.wav"
    local.write_bytes(b"fake")
    assert media.prepare_source(str(local), tmp_path / "work") == local
    assert media.prepare_source(local, tmp_path / "work") == local


def test_is_bilibili_source_distinguishes_urls_and_plain_paths():
    assert media.is_bilibili_source("BV123411m77L")
    assert media.is_bilibili_source("https://www.bilibili.com/video/BV123411m77L")
    assert media.is_bilibili_source("https://b23.tv/abc")
    assert not media.is_bilibili_source("performance_BV123411m77L.mp4")
    assert not media.is_bilibili_source("https://example.com/video.mp4")


def test_resolve_bvid_falls_back_to_page_body(monkeypatch):
    body = b"<html><link href='https://www.bilibili.com/video/BV1xx411c7mD'></html>"

    def fake_urlopen(request, timeout=30.0):
        return _FakeResponse(body=body, final_url="https://www.bilibili.com/")

    monkeypatch.setattr(media.urllib.request, "urlopen", fake_urlopen)
    assert media._resolve_bvid("https://b23.tv/short") == "BV1xx411c7mD"


def test_download_to_file_cleans_partial_file_on_failure(tmp_path, monkeypatch):
    class _BrokenResponse(_FakeResponse):
        def read(self, size=-1):
            raise RuntimeError("connection reset")

    monkeypatch.setattr(media, "_open_url", lambda *args, **kwargs: _BrokenResponse())
    output = tmp_path / "video.mp4"
    with pytest.raises(RuntimeError):
        media._download_to_file("https://example.com/video.mp4", output)
    assert not output.exists()
    assert not output.with_name(f"{output.name}.part").exists()


def test_download_with_ytdlp_cleans_session_dir_on_failure(tmp_path, monkeypatch):
    dest = tmp_path / "downloads"
    monkeypatch.setattr(media.shutil, "which", lambda name: "/usr/bin/yt-dlp")
    monkeypatch.setattr(
        media.subprocess,
        "run",
        lambda command, **kwargs: subprocess.CompletedProcess(command, 1, stdout="", stderr="boom"),
    )
    with pytest.raises(media.MediaError):
        media.download_with_ytdlp("https://example.com/watch?v=1", dest)
    assert list(dest.glob("ytdlp-*")) == []


def test_fetch_bytes_wraps_network_error(monkeypatch):
    def failing_urlopen(request, timeout=30.0):
        raise urllib.error.URLError("offline")

    monkeypatch.setattr(media.urllib.request, "urlopen", failing_urlopen)
    with pytest.raises(media.MediaError, match="offline"):
        media._fetch_bytes("https://example.com/api")
