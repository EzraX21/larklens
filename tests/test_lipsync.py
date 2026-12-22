from __future__ import annotations

import numpy as np

from .helpers import make_contour
from larklens.lipsync import _subsequence_dtw, compare_contours


def _melody(vibrato_rate: float, vibrato_cents: float, phase: float = 0.0):
    specs = []
    pitches = [69.0, 72.0, 74.0, 72.0, 69.0]
    for index, midi in enumerate(pitches):
        specs.append(
            {
                "start": index * 1.0,
                "end": index * 1.0 + 0.9,
                "midi": midi,
                "vibrato_rate": vibrato_rate,
                "vibrato_cents": vibrato_cents,
                "phase": phase,
            }
        )
    return make_contour(specs, total_duration=5.0)


def test_identical_contours_look_like_playback():
    live = _melody(6.0, 40.0)
    reference = _melody(6.0, 40.0)
    result = compare_contours(live, reference)
    assert result.verdict == "likely_playback"
    assert result.confidence > 0.7
    assert result.contour_correlation is not None
    assert result.contour_correlation > 0.9
    assert result.pitch_diff_cents is not None
    assert result.pitch_diff_cents < 5.0


def test_same_notes_different_vibrato_look_live():
    live = _melody(6.0, 40.0, phase=0.0)
    reference = _melody(5.0, 70.0, phase=1.5)
    result = compare_contours(live, reference)
    assert result.verdict == "likely_live"
    assert result.note_match_ratio > 0.8
    assert result.contour_correlation is not None
    assert result.contour_correlation < 0.5


def test_different_melodies_are_uncertain():
    live = make_contour(
        [
            {"start": 0.0, "end": 1.0, "midi": 60.0},
            {"start": 1.0, "end": 2.0, "midi": 61.0},
            {"start": 2.0, "end": 3.0, "midi": 62.0},
        ]
    )
    reference = make_contour(
        [
            {"start": 0.0, "end": 1.0, "midi": 80.0},
            {"start": 1.0, "end": 2.0, "midi": 81.0},
            {"start": 2.0, "end": 3.0, "midi": 82.0},
        ]
    )
    result = compare_contours(live, reference)
    assert result.verdict == "uncertain"


def test_empty_contour_is_uncertain():
    live = make_contour([{"start": 0.0, "end": 1.0, "midi": 69.0}])
    reference = make_contour([{"start": 0.0, "end": 1.0, "midi": 69.0}])
    result = compare_contours(live, reference)
    assert result.verdict == "uncertain"
    assert result.confidence == 0.0


def test_subsequence_dtw_path_covers_every_query_note():
    path = _subsequence_dtw(np.array([69.0, 71.0, 74.0]), np.array([69.0, 74.0]))
    assert path == [(0, 0), (1, 0), (2, 1)]


def _notes_contour(midis: list[float]):
    specs = []
    cursor = 0.0
    for midi in midis:
        specs.append({"start": cursor, "end": cursor + 0.5, "midi": float(midi)})
        cursor += 0.6
    return make_contour(specs, total_duration=cursor)


def test_matched_live_notes_are_counted_once():
    live = _notes_contour([2.0, 3.0, 4.0, 5.0, 2.0, 0.0])
    reference = _notes_contour([3.0, 5.0, 2.0, 2.0, 0.0, 2.0])
    result = compare_contours(live, reference)
    assert result.matched_notes == 4
    assert result.note_match_ratio == 4 / 6
