# 快速开始

## 一行代码分析

```python
from larklens import analyze

report = analyze("performance.mp4")                   # 本地视频/音频
report = analyze("BV123411m77L")                      # B 站链接或 BV 号
report = analyze("live.mp4", reference="studio.mp3")  # 附带原唱做假唱比对

print(report.summary())
report.plot("pitch.png")                              # 需要 larklens[plot]
report.save_json("report.json")
```

`analyze()` 支持的输入：

- 本地视频/音频路径
- B 站视频链接、裸 BV 号、`b23.tv` 短链
- 普通 `http(s)` 视频链接（需要系统安装 `yt-dlp`）

## 命令行

```bash
larklens analyze performance.mp4 --plot pitch.png --json report.json
larklens analyze live.mp4 --reference studio.mp3
larklens analyze BV123411m77L --backend spleeter
larklens analyze performance.mp4 --verbose           # 输出各阶段日志
larklens separate performance.mp4 -o out/            # 只做人声分离
```

`analyze` 的常用选项：

| 选项 | 说明 |
| --- | --- |
| `--reference`, `-r` | 参考版本（原唱/录音室版），用于假唱比对 |
| `--backend` | `auto` / `spleeter` / `demucs` / `none` |
| `--fmin`, `--fmax` | 基频跟踪范围（Hz） |
| `--plot` | 保存基频散点图 |
| `--json` | 保存完整报告为 JSON |
| `--keep-workdir` | 保留中间音频和分离结果 |
| `--workdir` | 指定中间文件目录 |
| `--verbose` | 输出阶段日志到 stderr |

完整参数见 [cli API](api/cli.md)。

## 自定义分析器

需要反复分析或修改参数时使用 `VocalAnalyzer` + `AnalysisConfig`：

```python
from larklens import VocalAnalyzer, AnalysisConfig

analyzer = VocalAnalyzer(AnalysisConfig(backend="spleeter", fmin=80, fmax=1000))
report = analyzer.analyze("live.mp4", reference="studio.mp3")

print(report.singing.vibrato_rate_hz)
print(report.tuning.verdict)
print(report.lip_sync.verdict if report.lip_sync else "未提供参考音频")
```

### 进度回调与日志

`VocalAnalyzer.analyze()` 和 `analyze()` 都支持 `progress` 回调：

```python
stages = []
report = analyze("performance.mp4", progress=stages.append)
print(stages)
# ['live:source', 'live:audio', 'live:separation', 'live:pitch']
```

提供参考音频时还会出现 `reference:source`、`reference:audio`、`reference:separation`、`reference:pitch`。

库使用标准库 `logging`，日志器名称为 `larklens` 及其子模块。默认不输出，可由应用配置：

```python
import logging

logging.basicConfig(level=logging.INFO)
```

## 拆开使用：只要某一步

```python
from larklens import extract_audio, separate_vocals, extract_pitch, plot_pitch_contour

audio = extract_audio("performance.mp4")            # ffmpeg 提取 wav
stems = separate_vocals(audio, backend="spleeter")  # stems.vocals / stems.accompaniment
contour = extract_pitch(stems.vocals)               # PitchContour：时间 + 基频 + 强度 + 谐噪比
plot_pitch_contour(contour, title="现场").savefig("pitch.png")
```

也可以直接使用指标层纯函数：

```python
from larklens import segment_notes, analyze_singing, analyze_tuning, compare_contours

notes = segment_notes(contour)
singing = analyze_singing(contour, notes)
tuning = analyze_tuning(contour)
```

## 报告内容

`AnalysisReport` 包含：

- `source`：输入来源
- `duration_s`：音频时长（秒）
- `backend`：实际使用的分离后端
- `contour`：`PitchContour`，逐帧基频（Hz，未发声为 `NaN`）、强度、谐噪比
- `notes`：切分出的音符列表
- `singing`：`SingingMetrics`
- `tuning`：`TuningMetrics`
- `lip_sync`：`LipSyncResult`，只有传入 `reference` 时才有
- `workdir`：保留中间文件时的目录路径

`report.summary()` 输出多行文本报告；`report.to_dict()` 返回可 JSON 序列化字典（不包含逐帧基频数组）；`report.save_json(path)` 写入 JSON；`report.plot(path)` 绘制并可选保存基频散点图。

各指标含义和判定规则见 [指标说明](metrics.md)。
