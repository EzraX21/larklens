from __future__ import annotations

import json
import logging

import matplotlib
import numpy as np

matplotlib.use("Agg")

from .helpers import tone, write_wav
from larklens import analyze, available_backends
from larklens.cli import main


def _melody_signal(sample_rate: int = 16000) -> np.ndarray:
    notes = [
        tone(440.0, 0.9, sample_rate=sample_rate, vibrato_rate=6.0, vibrato_cents=40.0),
        np.zeros(int(0.1 * sample_rate)),
        tone(523.25, 0.9, sample_rate=sample_rate, vibrato_rate=6.0, vibrato_cents=40.0),
        np.zeros(int(0.1 * sample_rate)),
        tone(659.25, 0.9, sample_rate=sample_rate, vibrato_rate=5.5, vibrato_cents=35.0),
    ]
    return np.concatenate(notes)


def test_analyze_end_to_end(tmp_path):
    source = write_wav(tmp_path / "performance.wav", _melody_signal())
    report = analyze(source, backend="none")
    assert report.backend == "none"
    assert report.duration_s > 2.5
    assert report.singing.note_count >= 3
    assert report.singing.skill_score is not None
    assert report.tuning.verdict in {"natural", "possibly_corrected", "likely_corrected"}
    assert report.lip_sync is None
    text = report.summary()
    assert "skill score" in text
    payload = json.loads(json.dumps(report.to_dict()))
    assert payload["singing"]["note_count"] == report.singing.note_count

    plot_path = tmp_path / "contour.png"
    report.plot(plot_path)
    assert plot_path.exists() and plot_path.stat().st_size > 0

    json_path = tmp_path / "report.json"
    report.save_json(json_path)
    assert json.loads(json_path.read_text(encoding="utf-8"))["backend"] == "none"


def test_analyze_with_identical_reference_is_playback(tmp_path):
    source = write_wav(tmp_path / "performance.wav", _melody_signal())
    report = analyze(source, reference=source, backend="none")
    assert report.lip_sync is not None
    assert report.lip_sync.verdict == "likely_playback"


def test_analyze_with_different_reference_is_uncertain(tmp_path):
    source = write_wav(tmp_path / "performance.wav", _melody_signal())
    other = write_wav(tmp_path / "other.wav", tone(220.0, 2.7))
    report = analyze(source, reference=other, backend="none")
    assert report.lip_sync is not None
    assert report.lip_sync.verdict == "uncertain"


def test_cli_analyze(tmp_path, capsys):
    source = write_wav(tmp_path / "performance.wav", _melody_signal())
    plot_path = tmp_path / "plot.png"
    json_path = tmp_path / "report.json"
    exit_code = main(
        [
            "analyze",
            str(source),
            "--backend",
            "none",
            "--plot",
            str(plot_path),
            "--json",
            str(json_path),
        ]
    )
    assert exit_code == 0
    output = capsys.readouterr().out
    assert "Singing analysis" in output
    assert plot_path.exists()
    assert json_path.exists()


def test_available_backends_contains_passthrough():
    assert "none" in available_backends()


def test_analyze_logs_pipeline_stages(tmp_path, caplog):
    source = write_wav(tmp_path / "performance.wav", _melody_signal())
    with caplog.at_level(logging.INFO, logger="larklens"):
        analyze(source, backend="none")
    messages = [record.getMessage() for record in caplog.records]
    assert any("preparing live source" in message for message in messages)
    assert any("extracting audio from" in message for message in messages)
    assert any("separating vocals with backend none" in message for message in messages)
    assert any("extracting pitch contour from" in message for message in messages)


def test_cli_verbose_accepts_flag(tmp_path, capsys):
    source = write_wav(tmp_path / "performance.wav", _melody_signal())
    exit_code = main(["analyze", str(source), "--backend", "none", "--verbose"])
    assert exit_code == 0
    assert "Singing analysis" in capsys.readouterr().out


def test_cli_separate_local_file(tmp_path, capsys):
    source = write_wav(tmp_path / "performance.wav", _melody_signal())
    output_dir = tmp_path / "out"
    exit_code = main(["separate", str(source), "--backend", "none", "-o", str(output_dir)])
    assert exit_code == 0
    assert (output_dir / "audio" / "audio.wav").exists()
    assert "vocals:" in capsys.readouterr().out


def test_analyze_accepts_config_overrides(tmp_path):
    source = write_wav(tmp_path / "performance.wav", _melody_signal())
    report = analyze(
        source,
        backend="none",
        time_step=0.02,
        sample_rate=16000,
        silence_threshold=0.05,
        voicing_threshold=0.5,
    )
    assert report.backend == "none"
    assert report.duration_s > 2.5
    assert report.singing.note_count >= 3


def test_analyze_reports_progress_stages(tmp_path):
    source = write_wav(tmp_path / "performance.wav", _melody_signal())
    stages: list[str] = []
    analyze(source, backend="none", progress=stages.append)
    assert stages == ["live:source", "live:audio", "live:separation", "live:pitch"]
