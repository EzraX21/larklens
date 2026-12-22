"""分析流程编排: 把媒体提取, 人声分离, 基频提取, 指标计算串成一条流水线

最常用的入口是 analyze(), 一行完成全流程;
需要反复分析或改参数时用 VocalAnalyzer + AnalysisConfig
"""

from __future__ import annotations

import dataclasses
import json
import logging
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .lipsync import LipSyncResult, compare_contours
from .media import extract_audio, prepare_source
from .metrics import (
    Note,
    SingingMetrics,
    TuningMetrics,
    analyze_singing,
    analyze_tuning,
    segment_notes,
)
from .pitch import PitchContour, extract_pitch
from .separation import SeparationResult, separate_vocals

logger = logging.getLogger(__name__)

ProgressCallback = Callable[[str], None]


@dataclass
class AnalysisConfig:
    """分析参数, 默认值对应视频里的做法 (75-1100 Hz, 10ms 一帧, 自动选分离后端)"""
    fmin: float = 75.0
    fmax: float = 1100.0
    time_step: float = 0.01
    backend: str = "auto"
    sample_rate: int = 44100
    silence_threshold: float = 0.03
    voicing_threshold: float = 0.45
    keep_workdir: bool = False


def _format_optional(value: float | None, suffix: str = "", digits: int = 1) -> str:
    """格式化可能为 None 的数值, None 显示 n/a"""
    if value is None:
        return "n/a"
    return f"{value:.{digits}f}{suffix}"


@dataclass
class AnalysisReport:
    """一次完整分析的结果, 包含基频轨迹, 音符, 唱功指标, 修音指标和可选的假唱比对"""
    source: str
    duration_s: float
    backend: str
    contour: PitchContour
    notes: list[Note]
    singing: SingingMetrics
    tuning: TuningMetrics
    lip_sync: LipSyncResult | None = None
    workdir: str | None = None

    def summary(self) -> str:
        """生成适合命令行打印的多行文本报告"""
        singing = self.singing
        tuning = self.tuning
        lines = [
            f"Singing analysis: {self.source}",
            f"  duration: {self.duration_s:.2f} s | separator: {self.backend} | voiced: {singing.voiced_ratio * 100:.1f}%",
            f"  pitch range: {singing.pitch_range_semitones:.1f} st"
            f" ({_format_optional(singing.pitch_min_hz, ' Hz', 0)} - {_format_optional(singing.pitch_max_hz, ' Hz', 0)})"
            f" | notes: {singing.note_count}",
            f"  intonation error: {_format_optional(singing.intonation_error_cents, ' cents')}"
            f" | pitch stability: {_format_optional(singing.pitch_stability_cents, ' cents')}",
            f"  vibrato: {_format_optional(singing.vibrato_rate_hz, ' Hz')},"
            f" {_format_optional(singing.vibrato_extent_cents, ' cents')}"
            f" (held notes: {_format_optional(None if singing.vibrato_ratio is None else singing.vibrato_ratio * 100, '%', 0)})",
            f"  harmonicity: {_format_optional(singing.harmonicity_db, ' dB')}",
            f"  skill score: {_format_optional(singing.skill_score, ' / 100')}",
            f"  pitch-correction check: {tuning.verdict} (score {tuning.pitch_correction_score:.2f},"
            f" flat runs {tuning.flat_run_ratio * 100:.0f}%)",
        ]
        if self.lip_sync is not None:
            lip = self.lip_sync
            line = (
                f"  lip-sync check: {lip.verdict} (confidence {lip.confidence:.2f},"
                f" note match {lip.note_match_ratio * 100:.0f}%,"
                f" pitch diff {_format_optional(lip.pitch_diff_cents, ' cents')},"
                f" contour corr {_format_optional(lip.contour_correlation, '', 2)})"
            )
            if lip.reason:
                line += f" [{lip.reason}]"
            lines.append(line)
        return "\n".join(lines)

    def to_dict(self) -> dict[str, Any]:
        """转成可 JSON 序列化的字典, 不包含逐帧基频数组以免文件过大"""
        payload: dict[str, Any] = {
            "source": self.source,
            "duration_s": self.duration_s,
            "backend": self.backend,
            "singing": dataclasses.asdict(self.singing),
            "tuning": dataclasses.asdict(self.tuning),
            "notes": [
                {
                    "start": note.start,
                    "end": note.end,
                    "midi": note.midi,
                    "frequency": note.frequency,
                    "deviation_cents": note.deviation_cents,
                    "vibrato": dataclasses.asdict(note.vibrato) if note.vibrato is not None else None,
                }
                for note in self.notes
            ],
            "lip_sync": dataclasses.asdict(self.lip_sync) if self.lip_sync is not None else None,
            "workdir": self.workdir,
        }
        return payload

    def save_json(self, path: str | Path) -> Path:
        """把报告保存为 JSON 文件, 返回文件路径"""
        output = Path(path)
        output.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        return output

    def plot(self, path: str | Path | None = None, **kwargs: Any):
        """绘制基频散点图, 传 path 时同时保存为图片, 返回 matplotlib Figure"""
        from .plot import plot_report

        return plot_report(self, path=path, **kwargs)


class VocalAnalyzer:
    """可复用的分析器, 同一份配置可以连续分析多个视频"""

    def __init__(self, config: AnalysisConfig | None = None) -> None:
        self.config = config or AnalysisConfig()

    def _pitch_from_source(
        self,
        source: str | Path,
        root: Path,
        label: str,
        progress: ProgressCallback | None = None,
    ) -> tuple[PitchContour, str]:
        """对单个输入跑完整链路: 下载/定位 -> 提取 wav -> 分离人声 -> 提基频"""
        cfg = self.config

        def emit(stage: str) -> None:
            if progress is not None:
                progress(f"{label}:{stage}")

        logger.info("preparing %s source %s", label, source)
        local = prepare_source(source, root / f"{label}_source")
        emit("source")
        audio = extract_audio(local, root / f"{label}_audio", sample_rate=cfg.sample_rate)
        emit("audio")
        separation: SeparationResult = separate_vocals(
            audio, backend=cfg.backend, output_dir=root / f"{label}_stems"
        )
        emit("separation")
        logger.info("extracting pitch contour from %s", separation.vocals)
        contour = extract_pitch(
            separation.vocals,
            fmin=cfg.fmin,
            fmax=cfg.fmax,
            time_step=cfg.time_step,
            silence_threshold=cfg.silence_threshold,
            voicing_threshold=cfg.voicing_threshold,
        )
        emit("pitch")
        return contour, separation.backend

    def analyze(
        self,
        source: str | Path,
        *,
        reference: str | Path | None = None,
        workdir: str | Path | None = None,
        progress: ProgressCallback | None = None,
    ) -> AnalysisReport:
        """分析一个现场视频/音频, 可附带参考版本做假唱比对

        中间文件 (下载的视频, 提取的 wav, 分离出的 stems) 默认放在临时目录,
        分析结束立即清理; 传 workdir 或 config.keep_workdir=True 可以保留
        """
        cfg = self.config
        temporary: tempfile.TemporaryDirectory[str] | None = None
        if workdir is not None:
            root = Path(workdir)
            root.mkdir(parents=True, exist_ok=True)
            keep_root = True
        elif cfg.keep_workdir:
            root = Path(tempfile.mkdtemp(prefix="larklens-"))
            keep_root = True
        else:
            temporary = tempfile.TemporaryDirectory(prefix="larklens-")
            root = Path(temporary.name)
            keep_root = False
        try:
            logger.info("analyzing %s (backend=%s)", source, cfg.backend)
            contour, backend = self._pitch_from_source(source, root, "live", progress=progress)
            notes = segment_notes(contour)
            singing = analyze_singing(contour, notes)
            tuning = analyze_tuning(contour)
            lip_sync = None
            if reference is not None:
                reference_contour, _ = self._pitch_from_source(
                    reference, root, "reference", progress=progress
                )
                lip_sync = compare_contours(contour, reference_contour)
            report = AnalysisReport(
                source=str(source),
                duration_s=float(contour.duration),
                backend=backend,
                contour=contour,
                notes=notes,
                singing=singing,
                tuning=tuning,
                lip_sync=lip_sync,
                workdir=str(root) if keep_root else None,
            )
        finally:
            # 无论成功失败都清理临时目录
            if temporary is not None:
                temporary.cleanup()
        return report


def analyze(
    source: str | Path,
    reference: str | Path | None = None,
    *,
    backend: str = "auto",
    fmin: float = 75.0,
    fmax: float = 1100.0,
    time_step: float = 0.01,
    sample_rate: int = 44100,
    silence_threshold: float = 0.03,
    voicing_threshold: float = 0.45,
    workdir: str | Path | None = None,
    keep_workdir: bool = False,
    progress: ProgressCallback | None = None,
) -> AnalysisReport:
    """一行代码完成分析

    示例:
        report = analyze("performance.mp4")
        report = analyze("live.mp4", reference="studio.mp3")
        report = analyze("BV123411m77L", backend="spleeter")
    """
    config = AnalysisConfig(
        backend=backend,
        fmin=fmin,
        fmax=fmax,
        time_step=time_step,
        sample_rate=sample_rate,
        silence_threshold=silence_threshold,
        voicing_threshold=voicing_threshold,
        keep_workdir=keep_workdir,
    )
    return VocalAnalyzer(config).analyze(source, reference=reference, workdir=workdir, progress=progress)
