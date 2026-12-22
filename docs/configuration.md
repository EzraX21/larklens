# 配置与后端

## `AnalysisConfig`

`AnalysisConfig` 控制完整分析流程的参数：

| 字段 | 默认值 | 说明 |
| --- | --- | --- |
| `fmin` | `75.0` | 基频跟踪下限（Hz） |
| `fmax` | `1100.0` | 基频跟踪上限（Hz） |
| `time_step` | `0.01` | 基频帧间隔（秒），默认 10ms 一帧 |
| `backend` | `"auto"` | 人声分离后端：`auto` / `spleeter` / `demucs` / `none` |
| `sample_rate` | `44100` | 提取音频时的采样率（Hz） |
| `silence_threshold` | `0.03` | Praat 静音阈值 |
| `voicing_threshold` | `0.45` | Praat 有声判定阈值，越高越严格 |
| `keep_workdir` | `False` | 是否保留中间文件目录 |

`analyze()` 顶层函数接受同样的参数，另外还支持 `reference`、`workdir`、`progress`：

```python
report = analyze(
    "live.mp4",
    reference="studio.mp3",
    backend="demucs",
    fmin=80,
    fmax=1000,
    time_step=0.01,
    sample_rate=44100,
    silence_threshold=0.03,
    voicing_threshold=0.45,
    progress=lambda stage: print(stage),
)
```

## 输入来源

`prepare_source(source, workdir)` 按以下顺序解析输入：

1. 如果 `source` 是 `Path` 或字符串路径且文件存在，直接返回本地路径；
2. 如果看起来是 B 站输入（裸 BV 号、`bilibili.com` / `b23.tv` 链接），调用 `download_bilibili()`；
3. 如果以 `http://` 或 `https://` 开头，调用 `download_with_ytdlp()`；
4. 其他情况抛出 `FileNotFoundError`。

B 站下载说明：

- 支持裸 BV 号、完整 B 站视频链接和 `b23.tv` 短链；
- `b23.tv` 短链会跟随跳转解析 BV 号，必要时从页面正文提取；
- 使用 `platform=html5` 的 `playurl` 接口获取免签名视频流；
- 视频流式下载到 `<bvid>.mp4`，下载时带 `Referer`。

## 分离后端解析

`resolve_backend(backend)` 的规则：

- `none`：直接返回输入音频，不做分离；
- `spleeter` / `demucs`：检查依赖是否已安装，未安装抛出 `BackendUnavailableError`；
- `auto`：按 `("spleeter", "demucs")` 顺序选择第一个可用的后端；
- 如果 `auto` 下没有任何可用后端，不会悄悄退化成 `none`，而是抛出 `BackendUnavailableError`，避免把混音误当成已分离人声分析；
- 未知后端名抛出 `ValueError`。

`available_backends()` 返回当前环境可用的后端名称列表（包含 `none`）。

### 各后端产物

| 后端 | 实现方式 | 产物路径（相对 `output_dir`） |
| --- | --- | --- |
| `spleeter` | 进程内调用 `spleeter.Separator`，默认 `spleeter:2stems` | `<音频名>/vocals.wav`、`<音频名>/accompaniment.wav` |
| `demucs` | 子进程 `python -m demucs.separate --two-stems vocals`，默认 `htdemucs` | `<model>/<音频名>/vocals.wav`、`no_vocals.wav` |
| `none` | 原样返回输入路径 | 输入路径本身，`accompaniment=None` |

## 日志与进度

- 库日志器：`larklens` 及子模块（`larklens.analyzer`、`larklens.media`、`larklens.separation`）。
- 包默认挂载 `NullHandler`，不配置日志时不会输出。
- CLI 的 `--verbose` 会把日志级别设为 `INFO` 并输出到 stderr。
- `progress` 回调接收阶段字符串：
  - 现场：`live:source`、`live:audio`、`live:separation`、`live:pitch`
  - 参考：`reference:source`、`reference:audio`、`reference:separation`、`reference:pitch`
