# 指标说明

所有指标都从 `PitchContour` 计算，不直接读取音频文件。指标属于启发式分析，不是专业鉴定结论。

## 基频轨迹 `PitchContour`

`extract_pitch()` 用 Praat 的 `To Pitch (ac)` 提取逐帧基频：

- `times`：每帧时间戳（秒）
- `frequency`：每帧基频（Hz），未发声为 `NaN`
- `strength`：周期强度 0..1
- `intensity_db` / `intensity_times`：强度（dB）及时间轴
- `harmonicity_db` / `harmonicity_times`：谐噪比（dB）及时间轴
- `duration`：音频总时长（秒）
- `sample_rate`：采样率（Hz）

常用属性：

- `voiced_mask`：有效基频帧掩码
- `voiced_ratio`：有声帧占比
- `midi`：基频换算成 MIDI 音高，未发声为 `NaN`
- `voiced_midi` / `voiced_times`：仅保留有声帧
- `intensity_on_pitch_grid(normalize=True)`：把强度插值到基频时间轴
- `harmonicity_on_pitch_grid()`：把谐噪比插值到基频时间轴

## 音符切分 `segment_notes`

参数：

- `max_gap=0.05`：相邻有声帧间隔超过该值切分
- `jump_semitones=0.4`：相邻帧音高变化阈值，实际阈值为 `max(jump_semitones, 30 * dt)`，避免把颤音误切
- `min_duration=0.06`：短于该时长的片段丢弃

每个 `Note` 的字段：

- `start` / `end`：起止时间（秒）
- `midi`：片段基频中位数对应的 MIDI 音高
- `frequency`：对应频率（Hz）
- `deviation_cents`：到最近标准半音的偏差（音分，正数偏高）
- `vibrato`：`Vibrato` 或 `None`
- `indices`：该音符在 `PitchContour` 中的帧索引

## 颤音检测 `detect_vibrato`

对单个音符：

1. 音分序列重采样到等间隔网格并去掉线性趋势；
2. 加 Hann 窗做 FFT（补零 8 倍）；
3. 在 4–8.5 Hz 找主峰作为颤音速率；
4. 时域标准差换算峰峰值：`extent = 2 * sqrt(2) * std`（音分）；
5. 主瓣能量占 3–10 Hz 总能量比例作为规则度。

不满足条件（时长不足 0.35 秒、幅度不足 15 音分、规则度不足 0.25）返回 `None`。

## 唱功指标 `SingingMetrics`

| 字段 | 含义 |
| --- | --- |
| `duration_s` | 音频时长（秒） |
| `voiced_ratio` | 有声帧占比 |
| `pitch_range_semitones` | 音域，有声帧 MIDI 的 5%–95% 分位差（半音） |
| `pitch_min_hz` / `pitch_max_hz` | 上述分位对应的频率 |
| `note_count` | 音符数量 |
| `intonation_error_cents` | 音准偏差：各音符 `abs(deviation_cents)` 按时长加权平均 |
| `pitch_stability_cents` | 稳定度：各音符去线性趋势后音分标准差的中位数 |
| `vibrato_rate_hz` | 长音（≥0.35s）颤音速率中位数 |
| `vibrato_extent_cents` | 长音颤音幅度中位数 |
| `vibrato_ratio` | 检测到颤音的长音占比 |
| `harmonicity_db` | 有声帧谐噪比中位数 |
| `skill_score` | 0–100 启发式唱功分 |
| `score_components` | 各分项归一化得分 |

### 唱功分公式

各分项归一化到 0..1 后按权重加权，缺失分项按剩余权重重新归一化：

| 分项 | 权重 | 规则 |
| --- | --- | --- |
| 音准 `intonation` | 30% | 偏差 0 音分得满分，60 音分及以上得 0 分 |
| 稳定度 `stability` | 25% | 波动 5 音分以内满分，50 音分及以上 0 分 |
| 颤音 `vibrato` | 15% | 速率接近 6 Hz、幅度接近 60 音分得高分；无颤音但有长音时给 0.4 保底 |
| 音域 `range` | 15% | 24 个半音（两个八度）得满分 |
| 音色 `tone` | 15% | 谐噪比 5 dB 得 0 分，20 dB 得满分 |

音符少于 3 个或有效帧不足 50 帧时 `skill_score=None`。

## 修音检测 `TuningMetrics`

| 字段 | 含义 |
| --- | --- |
| `semitone_alignment_ratio` | 有声帧落在标准半音 ±20 音分内的比例 |
| `median_offset_cents` | 有声帧到最近半音距离的中位数 |
| `flat_run_ratio` | 平直段占比：持续 ≥0.12 秒且窗口内最大最小音高差 ≤3 音分的帧占比 |
| `pitch_correction_score` | 综合得分 |
| `verdict` | `natural` / `possibly_corrected` / `likely_corrected` / `insufficient_data` |
| `details` | 本次使用的阈值 |

计算公式：

```text
score = 0.25 * alignment_ratio
      + 0.25 * clip(1 - median_offset / 40, 0, 1)
      + 0.50 * flat_run_ratio
```

判定：

- 有声帧少于 30：`insufficient_data`
- `score >= 0.65`：`likely_corrected`
- `score >= 0.45`：`possibly_corrected`
- 其他：`natural`

## 假唱比对 `LipSyncResult`

`compare_contours(live, reference)` 分别把两段轨迹切成音符，然后：

1. 用子序列 DTW 对齐两个音符 MIDI 序列，代价为音高差（半音），封顶 2.0；
2. 现场音符按容差 50 音分筛选匹配，同一个现场音符只保留音高差最小的一次配对；
3. `note_match_ratio = 匹配的现场音符数 / 现场音符数`；
4. `pitch_diff_cents` 为匹配音符音高差的中位数；
5. 对匹配且时长 ≥0.25 秒的音符，取音符内部去线性趋势后的音分起伏，重采样为 16 点后拼接计算皮尔逊相关系数 `contour_correlation`。

判定规则：

| 条件 | 结论 |
| --- | --- |
| 任一方音符数 < 3 | `uncertain`，`not enough notes to compare` |
| `note_match_ratio < 0.5` 或无匹配音符 | `uncertain`，`note sequences do not match` |
| `pitch_diff <= 15` 且相关系数 `>= 0.7`（或无法计算相关但匹配率 `>= 0.8` 且 `pitch_diff <= 10`） | `likely_playback` |
| 相关系数 `< 0.5` 且 `pitch_diff <= 60` | `likely_live` |
| 其他 | `uncertain` |

置信度公式：

- `likely_playback`：`clip(0.4 * closeness + 0.4 * corr_score + 0.2 * match_ratio, 0, 1)`，其中 `closeness = clip(1 - pitch_diff / 50, 0, 1)`
- `likely_live`：`clip(0.5 * (1 - max(corr, -1)) / 2 + 0.3 * match_ratio + 0.2 * closeness, 0, 1)`

## 局限

- 所有阈值和权重是经验值，仓库没有标注数据集或准确率评估。
- 伴奏残留、混响、音源质量、不同编曲/调性都会影响结果。
- 假唱判断假设参考音频是同一首歌的同一版本或高度相似版本。
- 分析是同步阻塞流程，不包含缓存、断点续跑或并发调度。
