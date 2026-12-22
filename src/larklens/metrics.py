"""唱功与修音指标: 全部是对 PitchContour 的纯函数计算, 不依赖音频文件

主要步骤:
1. segment_notes: 把连续的基频轨迹按停顿和跳变切成一个个音符
2. detect_vibrato: 对单个音符做 FFT, 检测 4-8.5 Hz 的颤音
3. analyze_singing: 汇总音域, 音准, 稳定度, 颤音, 谐噪比, 给出启发式唱功分
4. analyze_tuning: 统计基频吸附到标准半音的程度和完全平直的段落, 判断是否像修过音
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from .pitch import PitchContour, midi_to_hz


@dataclass
class Vibrato:
    """单个音符上的颤音检测结果"""
    rate_hz: float
    extent_cents: float
    regularity: float


@dataclass
class Note:
    """切分出来的一个音符

    start / end 是时间 (秒), midi 是该音符基频中位数对应的 MIDI 音高,
    deviation_cents 是它到最近标准半音的偏差 (正数偏高, 负数偏低)
    """
    start: float
    end: float
    midi: float
    frequency: float
    deviation_cents: float
    vibrato: Vibrato | None = None
    indices: np.ndarray | None = field(default=None, repr=False, compare=False)

    @property
    def duration(self) -> float:
        return self.end - self.start


@dataclass
class SingingMetrics:
    """唱功相关指标, 字段含义见 README"""
    duration_s: float
    voiced_ratio: float
    pitch_range_semitones: float
    pitch_min_hz: float | None
    pitch_max_hz: float | None
    note_count: int
    intonation_error_cents: float | None
    pitch_stability_cents: float | None
    vibrato_rate_hz: float | None
    vibrato_extent_cents: float | None
    vibrato_ratio: float | None
    harmonicity_db: float | None
    skill_score: float | None
    score_components: dict[str, float] = field(default_factory=dict)


@dataclass
class TuningMetrics:
    """修音检测指标, verdict 取 natural / possibly_corrected / likely_corrected / insufficient_data"""
    semitone_alignment_ratio: float
    median_offset_cents: float
    flat_run_ratio: float
    pitch_correction_score: float
    verdict: str
    details: dict[str, float] = field(default_factory=dict)


def segment_notes(
    contour: PitchContour,
    *,
    max_gap: float = 0.05,
    jump_semitones: float = 0.4,
    min_duration: float = 0.06,
) -> list[Note]:
    """把基频轨迹切成音符

    切分规则:
    - 相邻有声帧间隔超过 max_gap 秒, 说明中间有换气或停顿, 切一刀
    - 相邻帧音高变化超过阈值, 说明换音了, 切一刀
      阈值取 max(jump_semitones, 30 * dt): 6 Hz 颤音幅度 0.5 半音时
      每 10ms 最多变化约 0.25 半音, 30 半音/秒 的阈值不会把颤音误切
    - 短于 min_duration 的碎片丢弃
    """
    midi = contour.midi
    times = contour.times
    voiced_indices = np.flatnonzero(np.isfinite(midi))
    if voiced_indices.size == 0:
        return []
    dt = float(np.median(np.diff(times))) if times.size > 1 else 0.01
    step_threshold = max(jump_semitones, 30.0 * dt)
    segments: list[list[int]] = []
    current: list[int] = [int(voiced_indices[0])]
    for raw_index in voiced_indices[1:]:
        index = int(raw_index)
        previous = current[-1]
        gap = times[index] - times[previous]
        step = abs(midi[index] - midi[previous])
        if gap > max_gap or step > step_threshold:
            segments.append(current)
            current = [index]
            continue
        current.append(index)
    segments.append(current)

    notes: list[Note] = []
    for segment in segments:
        start = float(times[segment[0]])
        end = float(times[segment[-1]])
        if end - start < min_duration:
            continue
        indices = np.asarray(segment, dtype=int)
        # 用中位数代表音符音高, 比均值更抗颤音和个别离群帧的影响
        median_midi = float(np.median(midi[indices]))
        nearest_semitone = round(median_midi)
        notes.append(
            Note(
                start=start,
                end=end,
                midi=median_midi,
                frequency=float(midi_to_hz(median_midi)),
                deviation_cents=(median_midi - nearest_semitone) * 100.0,
                indices=indices,
            )
        )
    return notes


def detect_vibrato(
    times: np.ndarray,
    midi: np.ndarray,
    *,
    min_duration: float = 0.35,
    min_rate: float = 4.0,
    max_rate: float = 8.5,
    min_extent_cents: float = 15.0,
    min_regularity: float = 0.25,
) -> Vibrato | None:
    """检测单个音符内的颤音

    做法: 音分序列去掉线性趋势后加 Hann 窗做 FFT (补零 8 倍提高频率分辨率),
    在 4-8.5 Hz 找主峰. 主峰频率就是颤音速率, 时域标准差换算成峰峰值作为颤音幅度,
    主瓣能量占 3-10 Hz 总能量的比例作为规则度. 不满足条件返回 None
    """
    if times.size < 12:
        return None
    duration = float(times[-1] - times[0])
    if duration < min_duration:
        return None
    dt = float(np.median(np.diff(times)))
    if not np.isfinite(dt) or dt <= 0:
        return None
    # 先重采样到等间隔网格, 防止漏帧导致频谱错位
    sample_count = max(int(round(duration / dt)) + 1, 16)
    grid = np.linspace(float(times[0]), float(times[-1]), sample_count)
    cents = (np.asarray(midi, dtype=float) - float(np.median(midi))) * 100.0
    series = np.interp(grid, times, cents)
    # 去掉整体上滑或下滑的线性趋势, 只保留波动
    x = np.arange(series.size, dtype=float)
    slope, intercept = np.polyfit(x, series, 1)
    detrended = series - (slope * x + intercept)
    windowed = detrended * np.hanning(detrended.size)
    nfft = max(series.size * 8, 512)
    spectrum = np.fft.rfft(windowed, n=nfft)
    freqs = np.fft.rfftfreq(nfft, d=dt)
    power = np.abs(spectrum) ** 2
    band = (freqs >= min_rate) & (freqs <= max_rate)
    if not band.any():
        return None
    band_indices = np.flatnonzero(band)
    peak_index = int(band_indices[int(np.argmax(power[band]))])
    rate = float(freqs[peak_index])
    # 正弦信号峰峰值 = 2*sqrt(2)*标准差
    extent = float(2.0 * np.sqrt(2.0) * np.std(detrended))
    reference_band = (freqs >= 3.0) & (freqs <= 10.0)
    total = float(power[reference_band].sum())
    # 补零后主瓣会被摊到多个频点, 用主瓣宽度内的总能量算规则度
    main_lobe = np.abs(freqs - rate) <= max(2.5 / duration, 1.0)
    regularity = float(power[main_lobe].sum() / total) if total > 0 else 0.0
    if extent < min_extent_cents or regularity < min_regularity:
        return None
    return Vibrato(rate_hz=rate, extent_cents=extent, regularity=regularity)


def analyze_vibrato(notes: list[Note], contour: PitchContour) -> list[Note]:
    """给每个音符补上颤音检测结果, 原地修改并返回同一个列表"""
    midi = contour.midi
    for note in notes:
        if note.indices is None:
            note.vibrato = None
            continue
        note.vibrato = detect_vibrato(contour.times[note.indices], midi[note.indices])
    return notes


def _linear_detrended_cents(values_midi: np.ndarray) -> np.ndarray:
    """音符内音高序列转音分并去掉线性趋势, 用于衡量细微波动"""
    cents = (values_midi - float(np.median(values_midi))) * 100.0
    x = np.arange(cents.size, dtype=float)
    if cents.size < 2:
        return cents - cents.mean()
    slope, intercept = np.polyfit(x, cents, 1)
    return cents - (slope * x + intercept)


def analyze_singing(
    contour: PitchContour,
    notes: list[Note] | None = None,
) -> SingingMetrics:
    """汇总唱功指标并计算启发式唱功分

    唱功分公式 (0-100, 缺失的分项会按权重重新归一化):
        intonation 30%: 音准偏差 0 音分得满分, 60 音分及以上得 0 分
        stability  25%: 音符内波动 5 音分以内满分, 50 音分及以上 0 分
        vibrato    15%: 颤音速率接近 6 Hz 且幅度接近 60 音分得高分, 无颤音给 0.4 保底
        range      15%: 音域 24 个半音 (两个八度) 得满分
        tone       15%: 谐噪比 5 dB 得 0 分, 20 dB 得满分
    音符少于 3 个或有效帧不足 50 帧时不给分 (skill_score=None)
    """
    voiced_mask = contour.voiced_mask
    voiced_midi = contour.midi[voiced_mask]
    voiced_ratio = contour.voiced_ratio
    if notes is None:
        notes = segment_notes(contour)
    notes = analyze_vibrato(notes, contour)

    # 音域用 5%-95% 分位, 避免个别八度误判或尖叫帧拉大范围
    if voiced_midi.size >= 2:
        low_midi, high_midi = np.percentile(voiced_midi, [5, 95])
        pitch_range = float(high_midi - low_midi)
        low_hz = float(midi_to_hz(low_midi))
        high_hz = float(midi_to_hz(high_midi))
    else:
        pitch_range = 0.0
        low_hz = None
        high_hz = None

    # 音准偏差按音符时长加权平均, 长音比短音更能代表音准水平
    if notes:
        weights = np.asarray([max(note.duration, 1e-6) for note in notes])
        deviations = np.asarray([abs(note.deviation_cents) for note in notes])
        intonation_error = float(np.sum(deviations * weights) / np.sum(weights))
    else:
        intonation_error = None

    # 音符内稳定度: 去趋势后的音分标准差, 取所有音符的中位数
    stability_values: list[float] = []
    for note in notes:
        if note.indices is None or note.indices.size < 5:
            continue
        residual = _linear_detrended_cents(contour.midi[note.indices])
        stability_values.append(float(np.std(residual)))
    pitch_stability = float(np.median(stability_values)) if stability_values else None

    # 只统计持续 0.35 秒以上的长音, 短音来不及形成稳定颤音
    held_notes = [note for note in notes if note.duration >= 0.35]
    vibratos = [note.vibrato for note in held_notes if note.vibrato is not None]
    vibrato_rate = float(np.median([vibrato.rate_hz for vibrato in vibratos])) if vibratos else None
    vibrato_extent = float(np.median([vibrato.extent_cents for vibrato in vibratos])) if vibratos else None
    vibrato_ratio = float(len(vibratos) / len(held_notes)) if held_notes else None

    harmonicity = contour.harmonicity_on_pitch_grid()
    if harmonicity is not None:
        values = harmonicity[voiced_mask]
        values = values[np.isfinite(values)]
        harmonicity_db = float(np.median(values)) if values.size else None
    else:
        harmonicity_db = None

    # 逐项归一化到 0..1, 再按权重加权
    components: dict[str, float] = {}
    weights_by_component: dict[str, float] = {}
    if intonation_error is not None:
        components["intonation"] = float(np.clip(1.0 - intonation_error / 60.0, 0.0, 1.0))
        weights_by_component["intonation"] = 0.30
    if pitch_stability is not None:
        components["stability"] = float(np.clip(1.0 - max(pitch_stability - 5.0, 0.0) / 45.0, 0.0, 1.0))
        weights_by_component["stability"] = 0.25
    if vibrato_rate is not None and vibrato_extent is not None:
        rate_score = float(np.clip(1.0 - abs(vibrato_rate - 6.0) / 3.0, 0.0, 1.0))
        extent_score = float(np.clip(1.0 - abs(vibrato_extent - 60.0) / 120.0, 0.0, 1.0))
        components["vibrato"] = 0.5 * (rate_score + extent_score)
        weights_by_component["vibrato"] = 0.15
    elif held_notes:
        components["vibrato"] = 0.4
        weights_by_component["vibrato"] = 0.15
    components["range"] = float(np.clip(pitch_range / 24.0, 0.0, 1.0))
    weights_by_component["range"] = 0.15
    if harmonicity_db is not None:
        components["tone"] = float(np.clip((harmonicity_db - 5.0) / 15.0, 0.0, 1.0))
        weights_by_component["tone"] = 0.15

    if len(notes) >= 3 and int(voiced_mask.sum()) >= 50 and weights_by_component:
        total_weight = sum(weights_by_component.values())
        skill_score = (
            100.0
            * sum(components[name] * weight for name, weight in weights_by_component.items())
            / total_weight
        )
    else:
        skill_score = None

    return SingingMetrics(
        duration_s=float(contour.duration),
        voiced_ratio=float(voiced_ratio),
        pitch_range_semitones=pitch_range,
        pitch_min_hz=low_hz,
        pitch_max_hz=high_hz,
        note_count=len(notes),
        intonation_error_cents=intonation_error,
        pitch_stability_cents=pitch_stability,
        vibrato_rate_hz=vibrato_rate,
        vibrato_extent_cents=vibrato_extent,
        vibrato_ratio=vibrato_ratio,
        harmonicity_db=harmonicity_db,
        skill_score=skill_score,
        score_components=components,
    )


def _flat_run_coverage(midi: np.ndarray, times: np.ndarray, tolerance_cents: float, min_duration: float) -> float:
    """统计有多少比例的有声帧属于持续足够久且几乎完全平直的音高段

    修音软件会把音高锁在固定值上, 形成像直尺一样的水平线
    用滑动窗口检查每段连续有声帧, 窗口内最大最小音高差不超过 tolerance_cents 就算平直
    """
    voiced = np.isfinite(midi)
    if not voiced.any():
        return 0.0
    dt = float(np.median(np.diff(times))) if times.size > 1 else 0.01
    window = max(int(round(min_duration / dt)), 3)
    cents = midi * 100.0
    covered = np.zeros(midi.size, dtype=bool)
    index = 0
    while index < midi.size:
        if not voiced[index]:
            index += 1
            continue
        # 先找出一段连续有声的帧
        run_end = index
        while run_end + 1 < midi.size and voiced[run_end + 1] and times[run_end + 1] - times[run_end] <= 0.05:
            run_end += 1
        run_length = run_end - index + 1
        if run_length >= window:
            windows = sliding_window_view(cents[index : run_end + 1], window)
            flat = (windows.max(axis=1) - windows.min(axis=1)) <= tolerance_cents
            starts = np.flatnonzero(flat)
            if starts.size:
                diff = np.zeros(run_length + 1, dtype=np.int32)
                diff[starts] += 1
                diff[starts + window] -= 1
                covered[index : index + run_length] |= np.cumsum(diff[:-1]) > 0
        index = run_end + 1
    return float(covered.sum() / max(int(voiced.sum()), 1))


def analyze_tuning(
    contour: PitchContour,
    *,
    tolerance_cents: float = 20.0,
    flat_tolerance_cents: float = 3.0,
    flat_min_duration: float = 0.12,
) -> TuningMetrics:
    """判断基频轨迹是否有修音痕迹

    综合三个信号:
    - 半音吸附率: 有多少帧落在标准半音 ±20 音分内
    - 平均偏移: 有声帧到最近半音的距离中位数, 修音后通常只有几音分
    - 平直段占比: 持续 0.12 秒以上、波动不超过 3 音分的段落比例
      真人的嗓音有自然抖动和颤音, 修音后才会出现完全平直的基频

    加权得分 = 0.25*吸附率 + 0.25*(1 - 偏移/40) + 0.5*平直段占比
    >= 0.65 判 likely_corrected, >= 0.45 判 possibly_corrected, 其余判 natural
    """
    voiced_mask = contour.voiced_mask
    voiced_count = int(voiced_mask.sum())
    if voiced_count < 30:
        return TuningMetrics(
            semitone_alignment_ratio=0.0,
            median_offset_cents=0.0,
            flat_run_ratio=0.0,
            pitch_correction_score=0.0,
            verdict="insufficient_data",
        )
    midi = contour.midi
    voiced_midi = midi[voiced_mask]
    # 到最近半音的距离 (音分)
    offsets = np.abs((voiced_midi - np.round(voiced_midi)) * 100.0)
    alignment_ratio = float(np.mean(offsets <= tolerance_cents))
    median_offset = float(np.median(offsets))
    flat_ratio = _flat_run_coverage(midi, contour.times, flat_tolerance_cents, flat_min_duration)
    score = (
        0.25 * alignment_ratio
        + 0.25 * float(np.clip(1.0 - median_offset / 40.0, 0.0, 1.0))
        + 0.50 * flat_ratio
    )
    if score >= 0.65:
        verdict = "likely_corrected"
    elif score >= 0.45:
        verdict = "possibly_corrected"
    else:
        verdict = "natural"
    return TuningMetrics(
        semitone_alignment_ratio=alignment_ratio,
        median_offset_cents=median_offset,
        flat_run_ratio=flat_ratio,
        pitch_correction_score=float(score),
        verdict=verdict,
        details={
            "tolerance_cents": tolerance_cents,
            "flat_tolerance_cents": flat_tolerance_cents,
            "flat_min_duration": flat_min_duration,
        },
    )
