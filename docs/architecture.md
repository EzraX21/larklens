# 架构与流程

## 数据流

```text
输入 (本地路径 / B 站链接 / BV 号 / 普通 URL)
        │
        ▼
media.prepare_source ──► 本地媒体文件
        │
        ▼
media.extract_audio ──► 16bit PCM 单声道 wav
        │
        ▼
separation.separate_vocals ──► 人声 wav (vocals)
        │
        ▼
pitch.extract_pitch ──► PitchContour (基频 / 强度 / 谐噪比)
        │
        ├──► metrics.segment_notes ──► Note 列表
        ├──► metrics.analyze_singing ──► SingingMetrics
        └──► metrics.analyze_tuning ──► TuningMetrics
        │
        ▼
(可选) 参考音频走同一链路 ──► lipsync.compare_contours ──► LipSyncResult
```

`analyzer.py` 负责把上述步骤串成流水线，`AnalysisReport` 保存最终结果。

## 模块职责

| 模块 | 职责 |
| --- | --- |
| `larklens.analyzer` | 配置、报告、`VocalAnalyzer`、一行式 `analyze()`、流程编排 |
| `larklens.media` | 媒体下载、B 站接口、`ffmpeg` 音频提取、输入统一处理 |
| `larklens.separation` | 人声分离后端抽象与注册表（Spleeter / Demucs / none） |
| `larklens.pitch` | Praat/Parselmouth 封装、`PitchContour`、频率与 MIDI 转换 |
| `larklens.metrics` | 对 `PitchContour` 的纯函数指标计算：音符、唱功、修音 |
| `larklens.lipsync` | 现场与参考基频轨迹的音符 DTW 对齐和相关性比较 |
| `larklens.plot` | 基频散点图与报告图绘制（延迟导入 matplotlib） |
| `larklens.cli` | 命令行入口 `larklens analyze` / `larklens separate` |

## 分层特点

- **指标层是纯函数**：`metrics.py` 只依赖 `PitchContour` 和 `numpy`，不读取音频文件，方便用合成数据测试和复现。
- **分离后端可插拔**：`VocalSeparator` 抽象 + `SEPARATORS` 注册表统一不同后端；CLI 的 `--backend` 可选值直接来自注册表。
- **统一结果结构**：所有分离后端返回 `SeparationResult(vocals, accompaniment, backend)`，调用方不需要关心底层实现。
- **延迟导入重型依赖**：Spleeter、Demucs、matplotlib 都在实际使用时才导入或调用。

## 中间文件与工作目录

`VocalAnalyzer.analyze()` 为每次分析准备一个根目录：

- 默认使用 `tempfile.TemporaryDirectory`，分析结束（无论成功失败）都会清理；
- `keep_workdir=True` 时使用 `tempfile.mkdtemp(prefix="larklens-")` 并保留；
- 传入 `workdir=...` 时使用指定目录并保留。

根目录下的结构：

```text
<root>/
├── live_source/      # 下载的媒体文件（本地输入不创建）
├── live_audio/       # 提取的 wav
├── live_stems/       # 分离结果
├── reference_source/
├── reference_audio/
└── reference_stems/
```

## 错误处理

| 异常 | 场景 |
| --- | --- |
| `FileNotFoundError` | 本地输入、音频文件或媒体文件不存在 |
| `MediaError` | ffmpeg 失败、B 站接口失败、网络错误、yt-dlp 失败等 |
| `BackendUnavailableError` | 请求的分离后端未安装，或 `auto` 找不到可用后端 |
| `SeparationError` | 分离后端运行失败或没有产出人声文件 |
| `ValueError` | 未知后端名、无效的 `fmin`/`fmax` 等参数错误 |
| `RuntimeError` | 缺少 `praat-parselmouth` 等运行依赖 |
| `ImportError` | 调用绘图函数但未安装 matplotlib |

## 资源生命周期

- `analyze()` 的临时工作目录通过 `try/finally` 清理。
- `extract_audio()` 未传 `output_dir` 时创建的临时目录会在进程退出时通过 `atexit` 清理。
- B 站视频流式下载先写入 `.part` 文件，成功后原子替换为目标文件；失败时删除 `.part`。
- yt-dlp 每次下载使用独立的 `ytdlp-*` 子目录，失败时清理该目录。
