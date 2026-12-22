# metrics API

模块：`larklens.metrics`

所有函数都是对 `PitchContour` 的纯函数计算，不读取音频文件。

## 数据结构

### `Vibrato`

```python
@dataclass
class Vibrato:
    rate_hz: float
    extent_cents: float
    regularity: float
```

### `Note`

```python
@dataclass
class Note:
    start: float
    end: float
    midi: float
    frequency: float
    deviation_cents: float
    vibrato: Vibrato | None = None
    indices: np.ndarray | None = None
```

属性 `duration` 返回 `end - start`。

### `SingingMetrics`

```python
@dataclass
class SingingMetrics:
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
```

### `TuningMetrics`

```python
@dataclass
class TuningMetrics:
    semitone_alignment_ratio: float
    median_offset_cents: float
    flat_run_ratio: float
    pitch_correction_score: float
    verdict: str
    details: dict[str, float] = field(default_factory=dict)
```

`verdict` 取值：`natural`、`possibly_corrected`、`likely_corrected`、`insufficient_data`。

## 函数

### `segment_notes()`

```python
def segment_notes(
    contour: PitchContour,
    *,
    max_gap: float = 0.05,
    jump_semitones: float = 0.4,
    min_duration: float = 0.06,
) -> list[Note]: ...
```

按停顿和音高跳变切分音符，丢弃短于 `min_duration` 的片段。音符音高取片段 MIDI 中位数。

### `detect_vibrato()`

```python
def detect_vibrato(
    times: np.ndarray,
    midi: np.ndarray,
    *,
    min_duration: float = 0.35,
    min_rate: float = 4.0,
    max_rate: float = 8.5,
    min_extent_cents: float = 15.0,
    min_regularity: float = 0.25,
) -> Vibrato | None: ...
```

检测单个音符内的颤音，不满足条件返回 `None`。

### `analyze_vibrato()`

```python
def analyze_vibrato(notes: list[Note], contour: PitchContour) -> list[Note]: ...
```

给每个音符补上 `vibrato` 检测结果，原地修改并返回同一个列表。

### `analyze_singing()`

```python
def analyze_singing(
    contour: PitchContour,
    notes: list[Note] | None = None,
) -> SingingMetrics: ...
```

汇总音域、音准、稳定度、颤音、谐噪比和启发式唱功分。不传 `notes` 时自动调用 `segment_notes()`。公式和阈值见 [指标说明](../metrics.md)。

### `analyze_tuning()`

```python
def analyze_tuning(
    contour: PitchContour,
    *,
    tolerance_cents: float = 20.0,
    flat_tolerance_cents: float = 3.0,
    flat_min_duration: float = 0.12,
) -> TuningMetrics: ...
```

综合半音吸附率、平均偏移和平直段占比判断修音痕迹。有声帧少于 30 时返回 `insufficient_data`。规则见 [指标说明](../metrics.md)。
