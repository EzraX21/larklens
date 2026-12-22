# lipsync API

模块：`larklens.lipsync`

## `LipSyncResult`

```python
@dataclass
class LipSyncResult:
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
```

`verdict` 取值：

- `likely_playback`：音高和细节都几乎一致，疑似假唱/同一条音轨
- `likely_live`：音符相同但细节不同，像真唱
- `uncertain`：证据不足或音符序列不匹配

## `compare_contours()`

```python
def compare_contours(
    live: PitchContour,
    reference: PitchContour,
    *,
    match_tolerance_cents: float = 50.0,
    min_note_duration: float = 0.25,
) -> LipSyncResult: ...
```

步骤：

1. 两段轨迹各自调用 `segment_notes()` 切成音符序列；
2. 用子序列 DTW 对齐两个音符 MIDI 序列，代价为音高差（半音），封顶 2.0；
3. 对齐后音高差在 `match_tolerance_cents` 内的算匹配；同一个现场音符只保留音高差最小的一次配对；
4. 计算匹配率、音高差中位数，以及匹配长音内部去趋势起伏的皮尔逊相关系数；
5. 按阈值给出 `likely_playback` / `likely_live` / `uncertain`。

判定规则和置信度公式见 [指标说明](../metrics.md)。

## 边界行为

- 任一方音符数少于 3：`verdict="uncertain"`，`confidence=0.0`，`reason="not enough notes to compare"`
- 匹配率低于 0.5 或没有匹配音符：`uncertain`，`reason="note sequences do not match"`
- 相关系数样本少于 8 或任一方几乎无波动：`contour_correlation=None`
