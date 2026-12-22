"""假唱比对: 把现场版和参考版本 (原唱/录音室版) 的基频轨迹对齐后比较

思路来自视频: 把两段演唱的基频轨迹放在一起看, 音高和每个音的细节都一样,
就说明放的是同一条音轨 (假唱/对口型); 音符一样但细节不同, 则像真唱

具体步骤:
1. 两段轨迹各自切成音符序列 (复用 metrics.segment_notes)
2. 用子序列 DTW 对齐两个音符序列, 允许现场只是原曲的一段
3. 比较对齐后的音符音高差, 以及音符内部细微起伏 (颤音/滑音) 的相关系数
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .metrics import Note, segment_notes
from .pitch import PitchContour


@dataclass
class LipSyncResult:
    """假唱比对结果, verdict 取 likely_playback / likely_live / uncertain"""
    verdict: str
    confidence: float
    matched_notes: int
    live_notes: int
    reference_notes: int
    note_match_ratio: float
    pitch_diff_cents: float | None
    contour_correlation: float | None
    reason: str | None = None
    details: dict[str, float] = field(default_factory=dict)


def _subsequence_dtw(query: np.ndarray, target: np.ndarray, *, cap: float = 2.0) -> list[tuple[int, int]]:
    """子序列 DTW: query 必须整体对齐, target 可以从任意位置开始和结束

    代价是两个音符音高差 (半音), 超过 cap 后封顶, 防止离谱的八度错配主导路径
    dp[0][j] = 0 表示 target 前缀可以免费跳过, 这样现场片段能对上完整原曲
    返回对齐路径 [(query 下标, target 下标), ...]
    """
    if query.size == 0 or target.size == 0:
        return []
    cost = np.minimum(np.abs(query[:, None] - target[None, :]), cap)
    rows, cols = query.size, target.size
    dp = np.full((rows + 1, cols + 1), np.inf)
    dp[0, :] = 0.0
    for i in range(1, rows + 1):
        for j in range(1, cols + 1):
            # 三个方向分别对应: 两两配对, 跳过 query 一帧, 跳过 target 一帧
            best_previous = min(dp[i - 1, j - 1], dp[i - 1, j], dp[i, j - 1])
            dp[i, j] = cost[i - 1, j - 1] + best_previous
    # 终点取最后一行的最小值, 允许 target 末尾有剩余
    j = int(np.argmin(dp[rows, 1:])) + 1
    i = rows
    path: list[tuple[int, int]] = []
    while i > 0 and j > 0:
        path.append((i - 1, j - 1))
        remainder = dp[i, j] - cost[i - 1, j - 1]
        if np.isclose(dp[i - 1, j - 1], remainder):
            i, j = i - 1, j - 1
        elif np.isclose(dp[i - 1, j], remainder):
            i -= 1
        else:
            j -= 1
    path.reverse()
    return path


def _note_deviation_series(contour: PitchContour, note: Note, points: int = 16) -> np.ndarray | None:
    """取音符内部去掉线性趋势后的音分起伏, 重采样成固定点数方便比较"""
    if note.indices is None or note.indices.size < 4:
        return None
    midi = contour.midi[note.indices]
    cents = (midi - float(np.median(midi))) * 100.0
    x = np.arange(cents.size, dtype=float)
    slope, intercept = np.polyfit(x, cents, 1)
    residual = cents - (slope * x + intercept)
    grid = np.linspace(0.0, 1.0, points)
    source = np.linspace(0.0, 1.0, residual.size)
    return np.interp(grid, source, residual)


def _pearson(a: np.ndarray, b: np.ndarray) -> float | None:
    """皮尔逊相关系数, 样本太少或任一方几乎无波动时返回 None"""
    if a.size < 8 or b.size < 8:
        return None
    if np.std(a) < 1e-9 or np.std(b) < 1e-9:
        return None
    return float(np.corrcoef(a, b)[0, 1])


def compare_contours(
    live: PitchContour,
    reference: PitchContour,
    *,
    match_tolerance_cents: float = 50.0,
    min_note_duration: float = 0.25,
) -> LipSyncResult:
    """比较现场和参考的基频轨迹, 给出假唱倾向判断

    判定规则 (启发式):
    - 音符匹配率 < 50%: 不像同一首歌, 判 uncertain
    - 音符音高差中位数 <= 15 音分, 且音符内部起伏相关系数 >= 0.7
      (或音符几乎全匹配且音高差 <= 10 音分): 判 likely_playback
    - 音高差 <= 60 音分, 但相关系数 < 0.5: 同一首歌的不同演绎, 判 likely_live
    - 其他情况: 证据不足, 判 uncertain
    """
    live_notes = segment_notes(live)
    reference_notes = segment_notes(reference)
    if len(live_notes) < 3 or len(reference_notes) < 3:
        return LipSyncResult(
            verdict="uncertain",
            confidence=0.0,
            matched_notes=0,
            live_notes=len(live_notes),
            reference_notes=len(reference_notes),
            note_match_ratio=0.0,
            pitch_diff_cents=None,
            contour_correlation=None,
            reason="not enough notes to compare",
        )
    live_midi = np.asarray([note.midi for note in live_notes], dtype=float)
    reference_midi = np.asarray([note.midi for note in reference_notes], dtype=float)
    path = _subsequence_dtw(live_midi, reference_midi)

    # 对齐后音高差在容差内的才算真正匹配上的音符
    matched_by_live: dict[int, tuple[int, float]] = {}
    for live_index, reference_index in path:
        diff_cents = abs(live_midi[live_index] - reference_midi[reference_index]) * 100.0
        if diff_cents <= match_tolerance_cents:
            current = matched_by_live.get(live_index)
            if current is None or diff_cents < current[1]:
                matched_by_live[live_index] = (reference_index, diff_cents)
    matched_pairs = [
        (live_index, reference_index, diff_cents)
        for live_index, (reference_index, diff_cents) in sorted(matched_by_live.items())
    ]

    match_ratio = float(len(matched_pairs) / len(live_notes))
    pitch_diff = (
        float(np.median([diff for _, _, diff in matched_pairs])) if matched_pairs else None
    )

    # 收集每个匹配长音内部的起伏曲线, 拼起来算相关系数
    live_series: list[np.ndarray] = []
    reference_series: list[np.ndarray] = []
    for live_index, reference_index, _ in matched_pairs:
        live_note = live_notes[live_index]
        reference_note = reference_notes[reference_index]
        if live_note.duration < min_note_duration or reference_note.duration < min_note_duration:
            continue
        live_part = _note_deviation_series(live, live_note)
        reference_part = _note_deviation_series(reference, reference_note)
        if live_part is None or reference_part is None:
            continue
        live_series.append(live_part)
        reference_series.append(reference_part)
    correlation = None
    if live_series:
        correlation = _pearson(np.concatenate(live_series), np.concatenate(reference_series))

    if match_ratio < 0.5 or pitch_diff is None:
        return LipSyncResult(
            verdict="uncertain",
            confidence=0.0,
            matched_notes=len(matched_pairs),
            live_notes=len(live_notes),
            reference_notes=len(reference_notes),
            note_match_ratio=match_ratio,
            pitch_diff_cents=pitch_diff,
            contour_correlation=correlation,
            reason="note sequences do not match",
        )

    # closeness 衡量音高差有多小, 50 音分时降到 0
    closeness = float(np.clip(1.0 - pitch_diff / 50.0, 0.0, 1.0))
    if pitch_diff <= 15.0 and (
        (correlation is not None and correlation >= 0.7)
        or (correlation is None and match_ratio >= 0.8 and pitch_diff <= 10.0)
    ):
        corr_score = float(np.clip(correlation, 0.0, 1.0)) if correlation is not None else 0.7
        confidence = float(np.clip(0.4 * closeness + 0.4 * corr_score + 0.2 * match_ratio, 0.0, 1.0))
        return LipSyncResult(
            verdict="likely_playback",
            confidence=confidence,
            matched_notes=len(matched_pairs),
            live_notes=len(live_notes),
            reference_notes=len(reference_notes),
            note_match_ratio=match_ratio,
            pitch_diff_cents=pitch_diff,
            contour_correlation=correlation,
            details={"closeness": closeness},
        )
    if correlation is not None and correlation < 0.5 and pitch_diff <= 60.0:
        confidence = float(
            np.clip(0.5 * (1.0 - max(correlation, -1.0)) / 2.0 + 0.3 * match_ratio + 0.2 * closeness, 0.0, 1.0)
        )
        return LipSyncResult(
            verdict="likely_live",
            confidence=confidence,
            matched_notes=len(matched_pairs),
            live_notes=len(live_notes),
            reference_notes=len(reference_notes),
            note_match_ratio=match_ratio,
            pitch_diff_cents=pitch_diff,
            contour_correlation=correlation,
            details={"closeness": closeness},
        )
    return LipSyncResult(
        verdict="uncertain",
        confidence=0.0,
        matched_notes=len(matched_pairs),
        live_notes=len(live_notes),
        reference_notes=len(reference_notes),
        note_match_ratio=match_ratio,
        pitch_diff_cents=pitch_diff,
        contour_correlation=correlation,
        reason="contours are neither identical nor clearly different",
    )
