from __future__ import annotations

import pytest

from larklens import separation


def test_resolve_backend_none():
    assert separation.resolve_backend("none") == "none"


def test_resolve_backend_unknown_raises():
    with pytest.raises(ValueError):
        separation.resolve_backend("missing")


def test_resolve_backend_auto_prefers_spleeter(monkeypatch):
    monkeypatch.setattr(separation.SpleeterSeparator, "is_available", classmethod(lambda cls: True))
    monkeypatch.setattr(separation.DemucsSeparator, "is_available", classmethod(lambda cls: True))
    assert separation.resolve_backend("auto") == "spleeter"


def test_resolve_backend_auto_falls_back_to_demucs(monkeypatch):
    monkeypatch.setattr(separation.SpleeterSeparator, "is_available", classmethod(lambda cls: False))
    monkeypatch.setattr(separation.DemucsSeparator, "is_available", classmethod(lambda cls: True))
    assert separation.resolve_backend("auto") == "demucs"


def test_resolve_backend_auto_raises_when_none_installed(monkeypatch):
    monkeypatch.setattr(separation.SpleeterSeparator, "is_available", classmethod(lambda cls: False))
    monkeypatch.setattr(separation.DemucsSeparator, "is_available", classmethod(lambda cls: False))
    with pytest.raises(separation.BackendUnavailableError):
        separation.resolve_backend("auto")


def test_resolve_backend_requested_unavailable_raises(monkeypatch):
    monkeypatch.setattr(separation.DemucsSeparator, "is_available", classmethod(lambda cls: False))
    with pytest.raises(separation.BackendUnavailableError):
        separation.resolve_backend("demucs")


def test_separate_vocals_passthrough_returns_input(tmp_path):
    audio = tmp_path / "vocals.wav"
    audio.write_bytes(b"fake")
    result = separation.separate_vocals(audio, backend="none")
    assert result.vocals == audio
    assert result.accompaniment is None
    assert result.backend == "none"
