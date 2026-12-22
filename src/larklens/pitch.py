"""基频 (F0) 提取: 对 Praat / Parselmouth 的薄封装

视频里用 Parselmouth 计算每一帧的基频, 再画成散点图观察音高变化
这里额外一起取出强度 (intensity) 和谐噪比 (harmonicity), 后面判唱功会用到
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

# 十二平均律以 A4 = 440 Hz = MIDI 69 为基准
A4_HZ = 440.0
A4_MIDI = 69.0


def hz_to_midi(frequency: np.ndarray | float) -> np.ndarray:
    """频率 (Hz) 转 MIDI 音高, 非法或非正频率保持 NaN"""
    freq = np.asarray(frequency, dtype=float)
    midi = np.full(freq.shape, np.nan)
    mask = np.isfinite(freq) & (freq > 0)
    midi[mask] = A4_MIDI + 12.0 * np.log2(freq[mask] / A4_HZ)
    return midi


def midi_to_hz(midi: np.ndarray | float) -> np.ndarray:
    """MIDI 音高转频率 (Hz), 是 hz_to_midi 的逆运算"""
    return A4_HZ * 2.0 ** ((np.asarray(midi, dtype=float) - A4_MIDI) / 12.0)


@dataclass
class PitchContour:
    """一帧一帧的基频轨迹

    字段:
        times: 每帧时间戳 (秒)
        frequency: 每帧基频 (Hz), 未发声帧为 NaN
        strength: 每帧的周期强度 0..1, 可粗略看作发声置信度
        intensity_db: 强度 (dB), 与基频帧率可能不同, 所以单独存时间轴
        intensity_times: 强度的时间戳
        harmonicity_db: 谐噪比 (dB), 越低说明气声/噪声成分越多
        harmonicity_times: 谐噪比的时间戳
        duration: 音频总时长 (秒)
        sample_rate: 音频采样率 (Hz)
    """
    times: np.ndarray
    frequency: np.ndarray
    strength: np.ndarray | None = None
    intensity_db: np.ndarray | None = None
    intensity_times: np.ndarray | None = None
    harmonicity_db: np.ndarray | None = None
    harmonicity_times: np.ndarray | None = None
    duration: float = 0.0
    sample_rate: float = 0.0

    @property
    def voiced_mask(self) -> np.ndarray:
        """哪些帧检测到了有效基频"""
        return np.isfinite(self.frequency) & (self.frequency > 0)

    @property
    def voiced_ratio(self) -> float:
        """有声帧占比, 可粗略反映演唱的连续程度"""
        if self.frequency.size == 0:
            return 0.0
        return float(self.voiced_mask.mean())

    @property
    def midi(self) -> np.ndarray:
        """基频换算成 MIDI 音高, 未发声帧为 NaN"""
        return hz_to_midi(self.frequency)

    @property
    def voiced_midi(self) -> np.ndarray:
        """只保留有声帧的 MIDI 音高"""
        return self.midi[self.voiced_mask]

    @property
    def voiced_times(self) -> np.ndarray:
        """只保留有声帧的时间戳"""
        return self.times[self.voiced_mask]

    def intensity_on_pitch_grid(self, *, normalize: bool = True) -> np.ndarray | None:
        """把强度插值到基频帧的时间轴上

        normalize=True 时线性缩放到 0..1, 方便和视频里的左轴一样画图
        """
        values = _interp_finite(self.times, self.intensity_times, self.intensity_db)
        if values is None:
            return None
        if normalize:
            finite = values[np.isfinite(values)]
            if finite.size == 0:
                return np.full_like(values, np.nan)
            low, high = float(finite.min()), float(finite.max())
            span = high - low
            if span <= 1e-9:
                return np.zeros_like(values)
            values = np.clip((values - low) / span, 0.0, 1.0)
        return values

    def harmonicity_on_pitch_grid(self) -> np.ndarray | None:
        """把谐噪比插值到基频帧的时间轴上"""
        return _interp_finite(self.times, self.harmonicity_times, self.harmonicity_db)


def _interp_finite(
    target_times: np.ndarray,
    source_times: np.ndarray | None,
    source_values: np.ndarray | None,
) -> np.ndarray | None:
    """只在有限值上做线性插值, 目标范围之外返回 NaN"""
    if source_times is None or source_values is None:
        return None
    source_times = np.asarray(source_times, dtype=float)
    source_values = np.asarray(source_values, dtype=float)
    finite = np.isfinite(source_times) & np.isfinite(source_values)
    if not finite.any():
        return np.full(np.shape(target_times), np.nan)
    return np.interp(
        np.asarray(target_times, dtype=float),
        source_times[finite],
        source_values[finite],
        left=np.nan,
        right=np.nan,
    )


def extract_pitch(
    audio_path: str | Path,
    *,
    fmin: float = 75.0,
    fmax: float = 1100.0,
    time_step: float = 0.01,
    silence_threshold: float = 0.03,
    voicing_threshold: float = 0.45,
    octave_cost: float = 0.01,
    octave_jump_cost: float = 0.35,
    voiced_unvoiced_cost: float = 0.14,
    with_intensity: bool = True,
    with_harmonicity: bool = True,
) -> PitchContour:
    """用 Praat 的自相关法提取基频轨迹

    参数基本对应 Praat 的 To Pitch (ac) 设置:
        fmin / fmax: 跟踪的音高范围, 女声高音多可到 1100 Hz
        time_step: 帧间隔, 默认 10ms 一帧
        silence_threshold: 低于该能量的帧视为静音
        voicing_threshold: 判定有声的阈值, 越高越严格
        octave_cost / octave_jump_cost / voiced_unvoiced_cost: 抑制八度跳变和清浊误判的代价参数

    返回 PitchContour, 包含基频, 强度和谐噪比
    """
    try:
        import parselmouth
    except ImportError as exc:
        raise RuntimeError(
            "praat-parselmouth is required for pitch extraction; install `praat-parselmouth`"
        ) from exc
    if fmin <= 0 or fmax <= fmin:
        raise ValueError(f"require 0 < fmin < fmax, got fmin={fmin}, fmax={fmax}")
    path = Path(audio_path)
    if not path.exists():
        raise FileNotFoundError(f"audio file not found: {path}")
    sound = parselmouth.Sound(str(path))
    # to_pitch_ac 对应 Praat 的 To Pitch (ac), 参数比 to_pitch 更完整
    pitch = sound.to_pitch_ac(
        time_step=time_step,
        pitch_floor=fmin,
        pitch_ceiling=fmax,
        silence_threshold=silence_threshold,
        voicing_threshold=voicing_threshold,
        octave_cost=octave_cost,
        octave_jump_cost=octave_jump_cost,
        voiced_unvoiced_cost=voiced_unvoiced_cost,
    )
    selected = pitch.selected_array
    frequency = np.asarray(selected["frequency"], dtype=float)
    strength = np.asarray(selected["strength"], dtype=float)
    # Praat 用 0 表示未发声帧, 这里统一换成 NaN, 后续用 isfinite 判断
    frequency = np.where(frequency > 0, frequency, np.nan)
    contour = PitchContour(
        times=np.asarray(pitch.xs(), dtype=float),
        frequency=frequency,
        strength=strength,
        duration=float(sound.duration),
        sample_rate=float(sound.sampling_frequency),
    )
    if with_intensity:
        intensity = sound.to_intensity(time_step=time_step, minimum_pitch=fmin)
        values = np.asarray(intensity.values[0], dtype=float)
        # Praat 对静音帧返回 -300 dB 哨兵值, 同样转成 NaN
        contour.intensity_db = np.where(values <= -200.0, np.nan, values)
        contour.intensity_times = np.asarray(intensity.xs(), dtype=float)
    if with_harmonicity:
        harmonicity = sound.to_harmonicity(time_step=time_step, minimum_pitch=fmin)
        values = np.asarray(harmonicity.values[0], dtype=float)
        # 谐噪比的无定义帧是 -200 dB 左右的哨兵值, 阈值放宽到 -150 以防误判
        contour.harmonicity_db = np.where(values <= -150.0, np.nan, values)
        contour.harmonicity_times = np.asarray(harmonicity.xs(), dtype=float)
    return contour
