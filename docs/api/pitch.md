# pitch API

模块：`larklens.pitch`

## 音高换算

### `hz_to_midi()`

```python
def hz_to_midi(frequency: np.ndarray | float) -> np.ndarray: ...
```

频率（Hz）转 MIDI 音高（A4 = 440 Hz = MIDI 69），非法或非正频率保持 `NaN`。

### `midi_to_hz()`

```python
def midi_to_hz(midi: np.ndarray | float) -> np.ndarray: ...
```

MIDI 音高转频率（Hz），`hz_to_midi` 的逆运算。

## `PitchContour`

```python
@dataclass
class PitchContour:
    times: np.ndarray
    frequency: np.ndarray
    strength: np.ndarray | None = None
    intensity_db: np.ndarray | None = None
    intensity_times: np.ndarray | None = None
    harmonicity_db: np.ndarray | None = None
    harmonicity_times: np.ndarray | None = None
    duration: float = 0.0
    sample_rate: float = 0.0
```

字段说明：

- `frequency`：每帧基频（Hz），未发声帧为 `NaN`
- `strength`：周期强度 0..1
- `intensity_db` / `intensity_times`：强度（dB）及时间轴，帧率可能与基频不同
- `harmonicity_db` / `harmonicity_times`：谐噪比（dB）及时间轴
- `duration`：音频总时长（秒）
- `sample_rate`：采样率（Hz）

属性：

| 属性 | 说明 |
| --- | --- |
| `voiced_mask` | `isfinite(frequency) & (frequency > 0)` |
| `voiced_ratio` | 有声帧占比 |
| `midi` | 基频换算成 MIDI 音高，未发声为 `NaN` |
| `voiced_midi` | 只保留有声帧的 MIDI 音高 |
| `voiced_times` | 只保留有声帧的时间戳 |

方法：

### `intensity_on_pitch_grid(normalize=True)`

```python
def intensity_on_pitch_grid(self, *, normalize: bool = True) -> np.ndarray | None: ...
```

把强度插值到基频帧时间轴；`normalize=True` 时线性缩放到 0..1。缺少强度数据返回 `None`。

### `harmonicity_on_pitch_grid()`

```python
def harmonicity_on_pitch_grid(self) -> np.ndarray | None: ...
```

把谐噪比插值到基频帧时间轴。缺少谐噪比数据返回 `None`。

## `extract_pitch()`

```python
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
) -> PitchContour: ...
```

用 Praat 的自相关法 `Sound.to_pitch_ac` 提取基频轨迹：

- Praat 用 `0` 表示未发声帧，这里统一转换为 `NaN`
- 强度中的 `-300 dB` 静音哨兵值（`<= -200`）转换为 `NaN`
- 谐噪比中的无定义值（`<= -150`）转换为 `NaN`
- 缺少 `praat-parselmouth` 时抛出 `RuntimeError`
- `fmin <= 0` 或 `fmax <= fmin` 时抛出 `ValueError`
- 文件不存在抛出 `FileNotFoundError`
