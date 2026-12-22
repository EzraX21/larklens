"""larklens (云雀镜): 开箱即用的唱功与假唱分析包

基于视频《一眼就能看出唱功和假唱? 用软件来分析一下跨年演唱会的歌手们!》的方法:
- Spleeter 分离人声与伴奏
- Parselmouth (Praat) 提取基频轨迹
- 从基频轨迹计算唱功指标, 修音痕迹和假唱倾向

最简单的用法:
    from larklens import analyze
    report = analyze("performance.mp4")
    print(report.summary())
    report.plot("pitch.png")
"""

import logging

logging.getLogger(__name__).addHandler(logging.NullHandler())

from .analyzer import AnalysisConfig, AnalysisReport, VocalAnalyzer, analyze
from .lipsync import LipSyncResult, compare_contours
from .media import MediaError, download_bilibili, extract_audio, prepare_source
from .metrics import (
    Note,
    SingingMetrics,
    TuningMetrics,
    Vibrato,
    analyze_singing,
    analyze_tuning,
    analyze_vibrato,
    detect_vibrato,
    segment_notes,
)
from .pitch import PitchContour, extract_pitch, hz_to_midi, midi_to_hz
from .plot import plot_pitch_contour, plot_report
from .separation import (
    BackendUnavailableError,
    DemucsSeparator,
    PassthroughSeparator,
    SeparationError,
    SeparationResult,
    SpleeterSeparator,
    VocalSeparator,
    available_backends,
    separate_vocals,
)

__version__ = "0.2.0"

__all__ = [
    "AnalysisConfig",
    "AnalysisReport",
    "BackendUnavailableError",
    "DemucsSeparator",
    "LipSyncResult",
    "MediaError",
    "Note",
    "PassthroughSeparator",
    "PitchContour",
    "SeparationError",
    "SeparationResult",
    "SingingMetrics",
    "SpleeterSeparator",
    "TuningMetrics",
    "Vibrato",
    "VocalAnalyzer",
    "VocalSeparator",
    "__version__",
    "analyze",
    "analyze_singing",
    "analyze_tuning",
    "analyze_vibrato",
    "available_backends",
    "compare_contours",
    "detect_vibrato",
    "download_bilibili",
    "extract_audio",
    "extract_pitch",
    "hz_to_midi",
    "midi_to_hz",
    "plot_pitch_contour",
    "plot_report",
    "prepare_source",
    "segment_notes",
    "separate_vocals",
]
