from __future__ import annotations

import builtins

import numpy as np
import pytest

from .helpers import make_contour, tone, write_wav
from larklens.pitch import extract_pitch
from larklens.plot import plot_pitch_contour


def test_extract_pitch_finds_sine_frequency(tmp_path):
    sample_rate = 16000
    signal = tone(440.0, 2.0, sample_rate=sample_rate)
    path = write_wav(tmp_path / "a4.wav", signal, sample_rate)
    contour = extract_pitch(path, fmin=75.0, fmax=1100.0, time_step=0.01)
    voiced = contour.voiced_mask
    assert voiced.mean() > 0.6
    assert abs(float(np.nanmedian(contour.frequency)) - 440.0) < 5.0
    assert contour.intensity_db is not None
    assert contour.harmonicity_db is not None
    assert contour.duration > 1.9


def test_contour_helpers():
    from .helpers import make_contour

    contour = make_contour([{"start": 0.0, "end": 1.0, "midi": 69.0}])
    assert abs(float(np.nanmedian(contour.voiced_midi)) - 69.0) < 1e-6
    normalized = contour.intensity_on_pitch_grid()
    assert normalized is None


def test_plot_pitch_contour_reports_missing_matplotlib(monkeypatch):
    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name.startswith("matplotlib"):
            raise ImportError("No module named 'matplotlib'")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    contour = make_contour([{"start": 0.0, "end": 1.0, "midi": 69.0}])
    with pytest.raises(ImportError, match=r"larklens\[plot\]"):
        plot_pitch_contour(contour)
