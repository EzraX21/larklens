"""基频散点图绘制: 复刻视频里的图表样式

右轴: 基频 (Hz), 蓝色散点表示每一帧的基频, 青色水平线是每个标准半音的参考线
左轴: 归一化到 0..1 的强度曲线, 用来看哪里在发声, 哪里在换气
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from .pitch import PitchContour, midi_to_hz


def plot_pitch_contour(
    contour: PitchContour,
    *,
    ax=None,
    title: str | None = None,
    show_intensity: bool = True,
    semitone_lines: bool = True,
    fmin: float | None = None,
    fmax: float | None = None,
    figsize: tuple[float, float] = (10, 4),
    color: str = "#1f77b4",
    point_size: float = 4.0,
):
    """画一张基频散点图, 返回 matplotlib Figure"""
    try:
        import matplotlib.pyplot as plt
    except ImportError as exc:
        raise ImportError(
            "matplotlib is required for plotting; install it with `pip install 'larklens[plot]'`"
        ) from exc

    if ax is None:
        fig, ax = plt.subplots(figsize=figsize)
    else:
        fig = ax.figure
    voiced = contour.voiced_mask
    times = contour.times[voiced]
    frequency = contour.frequency[voiced]
    if times.size:
        ax.scatter(times, frequency, s=point_size, c=color, alpha=0.85, linewidths=0, zorder=3)

    # 没指定范围时按实际基频自动留出边界
    if fmin is None:
        fmin = float(np.nanmin(frequency)) if frequency.size else 75.0
    if fmax is None:
        fmax = float(np.nanmax(frequency)) if frequency.size else 600.0
    # 把频率范围换算成 MIDI 范围, 在每个半音频率上画一条水平参考线
    low_midi = int(np.floor(69 + 12 * np.log2(max(fmin, 1.0) / 440.0)))
    high_midi = int(np.ceil(69 + 12 * np.log2(max(fmax, 1.0) / 440.0)))
    if semitone_lines:
        for midi in range(low_midi, high_midi + 1):
            hz = float(midi_to_hz(midi))
            if fmin * 0.95 <= hz <= fmax * 1.05:
                ax.axhline(hz, color="#2a9d8f", linewidth=0.7, alpha=0.6, zorder=1)
    span = max(fmax - fmin, 1.0)
    ax.set_ylim(fmin - span * 0.03, fmax + span * 0.03)
    end_time = contour.duration if contour.duration > 0 else float(contour.times[-1]) if contour.times.size else 1.0
    ax.set_xlim(0.0, end_time)
    ax.set_xlabel("time [s]")
    ax.set_ylabel("fundamental frequency [Hz]")
    # 基频轴放右边, 和视频里的图保持一致
    ax.yaxis.tick_right()
    ax.yaxis.set_label_position("right")
    if title:
        ax.set_title(title)

    if show_intensity:
        intensity = contour.intensity_on_pitch_grid(normalize=True)
        if intensity is not None:
            # 用 twinx 叠加左侧 0..1 的强度轴, 让基频散点浮在上面
            left = ax.twinx()
            left.plot(contour.times, intensity, color="#2a9d8f", linewidth=0.9, alpha=0.7, zorder=2)
            left.set_ylim(0.0, 1.0)
            left.set_ylabel("intensity (normalized)")
            left.patch.set_visible(False)
            ax.set_zorder(left.get_zorder() + 1)
            ax.patch.set_visible(False)
    return fig


def plot_report(report, path: str | Path | None = None, *, figsize: tuple[float, float] = (12, 4.5), **kwargs: Any):
    """根据分析报告画基频图, 标题带上唱功分, 修音和假唱结论"""
    score = report.singing.skill_score
    score_text = f"{score:.0f}/100" if score is not None else "n/a"
    title = kwargs.pop(
        "title",
        f"{Path(report.source).name} | skill {score_text} | tuning: {report.tuning.verdict}",
    )
    if report.lip_sync is not None:
        title += f" | lip-sync: {report.lip_sync.verdict}"
    fig = plot_pitch_contour(report.contour, title=title, figsize=figsize, **kwargs)
    if path is not None:
        output = Path(path)
        output.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(output, dpi=150, bbox_inches="tight")
    return fig
