"""测试辅助: 用标准库 wave 生成合成音频和合成基频轨迹, 不依赖真实录音"""

from __future__ import annotations

import wave
from pathlib import Path
from typing import Any

import numpy as np

from singlens.pitch import PitchContour, midi_to_hz


def write_wav(path: Path, samples: np.ndarray, sample_rate: int = 16000) -> Path:
    """把 -1..1 的浮点采样写成 16bit 单声道 wav"""
    clipped = np.clip(samples, -1.0, 1.0)
    data = (clipped * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(data.tobytes())
    return path


def tone(
    frequency: float,
    duration: float,
    *,
    sample_rate: int = 16000,
    vibrato_rate: float = 0.0,
    vibrato_cents: float = 0.0,
    harmonics: tuple[float, ...] = (1.0, 0.5, 0.25),
) -> np.ndarray:
    """生成带泛音, 可选颤音和首尾淡入淡出的合成人声近似信号"""
    t = np.arange(int(round(duration * sample_rate))) / sample_rate
    inst_freq = np.full_like(t, frequency)
    if vibrato_rate > 0 and vibrato_cents > 0:
        # 颤音按半音偏移做正弦调制, 再换算成瞬时频率
        semitone_dev = (vibrato_cents / 100.0) * np.sin(2 * np.pi * vibrato_rate * t)
        inst_freq = frequency * 2.0 ** (semitone_dev / 12.0)
    # 对瞬时频率积分得到相位, 再加多个泛音让谐噪比指标有意义
    phase = 2 * np.pi * np.cumsum(inst_freq) / sample_rate
    signal = np.zeros_like(t)
    for index, amplitude in enumerate(harmonics, start=1):
        signal += amplitude * np.sin(index * phase)
    # 20ms 淡入淡出, 避免首尾突变引入宽带噪声
    envelope = np.minimum(1.0, np.minimum(t / 0.02, (duration - t) / 0.02))
    return 0.3 * signal * envelope


def make_contour(
    notes: list[dict[str, Any]],
    *,
    total_duration: float | None = None,
    time_step: float = 0.01,
) -> PitchContour:
    """按音符描述列表直接构造 PitchContour, 跳过音频提取步骤

    每个音符字典支持 start, end, midi, 以及可选的 vibrato_rate, vibrato_cents, phase, jitter_cents
    """
    end = total_duration if total_duration is not None else max(n["end"] for n in notes)
    times = np.arange(0.0, end, time_step)
    frequency = np.full(times.shape, np.nan)
    for spec in notes:
        mask = (times >= spec["start"]) & (times < spec["end"])
        local = times[mask] - spec["start"]
        semitones = np.full(local.shape, float(spec["midi"]))
        if spec.get("vibrato_rate"):
            semitones += (spec.get("vibrato_cents", 0.0) / 100.0) * np.sin(
                2 * np.pi * spec["vibrato_rate"] * local + spec.get("phase", 0.0)
            )
        if spec.get("jitter_cents"):
            rng = np.random.default_rng(spec.get("seed", 0))
            semitones += rng.normal(0.0, spec["jitter_cents"] / 100.0, size=local.shape)
        frequency[mask] = midi_to_hz(semitones)
    return PitchContour(times=times, frequency=frequency, duration=end)
