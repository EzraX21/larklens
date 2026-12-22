from __future__ import annotations

import numpy as np

from .helpers import make_contour
from larklens.metrics import (
    analyze_singing,
    analyze_tuning,
    detect_vibrato,
    segment_notes,
)


def test_segment_notes_two_notes():
    contour = make_contour(
        [
            {"start": 0.0, "end": 1.0, "midi": 69.0},
            {"start": 1.1, "end": 2.0, "midi": 72.0},
        ]
    )
    notes = segment_notes(contour)
    assert len(notes) == 2
    assert abs(notes[0].midi - 69.0) < 0.05
    assert abs(notes[1].midi - 72.0) < 0.05
    assert abs(notes[0].deviation_cents) < 5.0


def test_detect_vibrato_rate_and_extent():
    times = np.arange(0.0, 1.5, 0.01)
    midi = 69.0 + 0.4 * np.sin(2 * np.pi * 6.0 * times)
    vibrato = detect_vibrato(times, midi)
    assert vibrato is not None
    assert abs(vibrato.rate_hz - 6.0) < 0.5
    assert abs(vibrato.extent_cents - 80.0) < 15.0


def test_tuning_flags_flat_autotuned_contour():
    contour = make_contour([{"start": 0.0, "end": 3.0, "midi": 69.0}])
    tuning = analyze_tuning(contour)
    assert tuning.flat_run_ratio > 0.9
    assert tuning.verdict == "likely_corrected"
    assert tuning.pitch_correction_score > 0.65


def test_tuning_natural_vibrato_is_not_flagged():
    contour = make_contour(
        [
            {"start": 0.0, "end": 1.2, "midi": 69.0, "vibrato_rate": 6.0, "vibrato_cents": 40.0},
            {"start": 1.2, "end": 2.4, "midi": 71.0, "vibrato_rate": 5.5, "vibrato_cents": 35.0},
        ]
    )
    tuning = analyze_tuning(contour)
    assert tuning.flat_run_ratio < 0.2
    assert tuning.verdict == "natural"


def test_analyze_singing_reports_vibrato_and_score():
    contour = make_contour(
        [
            {"start": 0.0, "end": 1.0, "midi": 69.0, "vibrato_rate": 6.0, "vibrato_cents": 45.0},
            {"start": 1.0, "end": 2.0, "midi": 72.0, "vibrato_rate": 6.0, "vibrato_cents": 45.0},
            {"start": 2.0, "end": 3.0, "midi": 76.0, "vibrato_rate": 6.0, "vibrato_cents": 45.0},
        ]
    )
    metrics = analyze_singing(contour)
    assert metrics.note_count == 3
    assert metrics.vibrato_rate_hz is not None
    assert abs(metrics.vibrato_rate_hz - 6.0) < 0.6
    assert metrics.vibrato_extent_cents is not None
    assert abs(metrics.vibrato_extent_cents - 90.0) < 20.0
    assert metrics.skill_score is not None
    assert 0.0 <= metrics.skill_score <= 100.0
    assert metrics.pitch_range_semitones > 6.0


def test_analyze_singing_handles_empty_contour():
    contour = make_contour([{"start": 0.0, "end": 1.0, "midi": 69.0}])
    contour.frequency[:] = np.nan
    metrics = analyze_singing(contour)
    assert metrics.note_count == 0
    assert metrics.skill_score is None
    assert metrics.intonation_error_cents is None


def test_tuning_reports_insufficient_data_for_short_contour():
    contour = make_contour([{"start": 0.0, "end": 0.2, "midi": 69.0}])
    tuning = analyze_tuning(contour)
    assert tuning.verdict == "insufficient_data"
    assert tuning.pitch_correction_score == 0.0


def test_segment_notes_drops_short_fragments():
    contour = make_contour(
        [
            {"start": 0.0, "end": 0.03, "midi": 69.0},
            {"start": 0.1, "end": 0.6, "midi": 72.0},
        ]
    )
    notes = segment_notes(contour)
    assert len(notes) == 1
    assert abs(notes[0].midi - 72.0) < 0.05


def test_detect_vibrato_ignores_short_note():
    times = np.arange(0.0, 0.2, 0.01)
    midi = 69.0 + 0.4 * np.sin(2 * np.pi * 6.0 * times)
    assert detect_vibrato(times, midi) is None
