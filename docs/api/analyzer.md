# analyzer API

模块：`larklens.analyzer`

## `AnalysisConfig`

```python
@dataclass
class AnalysisConfig:
    fmin: float = 75.0
    fmax: float = 1100.0
    time_step: float = 0.01
    backend: str = "auto"
    sample_rate: int = 44100
    silence_threshold: float = 0.03
    voicing_threshold: float = 0.45
    keep_workdir: bool = False
```

字段说明见 [配置与后端](../configuration.md)。

## `AnalysisReport`

```python
@dataclass
class AnalysisReport:
    source: str
    duration_s: float
    backend: str
    contour: PitchContour
    notes: list[Note]
    singing: SingingMetrics
    tuning: TuningMetrics
    lip_sync: LipSyncResult | None = None
    workdir: str | None = None
```

方法：

| 方法 | 说明 |
| --- | --- |
| `summary() -> str` | 生成多行文本报告 |
| `to_dict() -> dict[str, Any]` | 转成可 JSON 序列化字典，不包含逐帧基频数组 |
| `save_json(path) -> Path` | 保存 JSON 文件并返回路径 |
| `plot(path=None, **kwargs)` | 绘制基频散点图，传 `path` 时保存图片，返回 matplotlib Figure |

`to_dict()` 中 `notes` 包含 `start`、`end`、`midi`、`frequency`、`deviation_cents` 和 `vibrato`；`lip_sync` 为 `None` 或序列化后的字典。

## `VocalAnalyzer`

```python
class VocalAnalyzer:
    def __init__(self, config: AnalysisConfig | None = None) -> None: ...

    def analyze(
        self,
        source: str | Path,
        *,
        reference: str | Path | None = None,
        workdir: str | Path | None = None,
        progress: Callable[[str], None] | None = None,
    ) -> AnalysisReport: ...
```

同一份配置可以连续分析多个输入。`workdir` 会保留中间文件；不传时按 `keep_workdir` 决定使用临时目录还是保留目录。

## `analyze()`

```python
def analyze(
    source: str | Path,
    reference: str | Path | None = None,
    *,
    backend: str = "auto",
    fmin: float = 75.0,
    fmax: float = 1100.0,
    time_step: float = 0.01,
    sample_rate: int = 44100,
    silence_threshold: float = 0.03,
    voicing_threshold: float = 0.45,
    workdir: str | Path | None = None,
    keep_workdir: bool = False,
    progress: Callable[[str], None] | None = None,
) -> AnalysisReport: ...
```

一行完成全流程：解析输入 → 提取音频 → 分离人声 → 提取基频 → 计算指标；传入 `reference` 时额外分析参考音频并做假唱比对。

示例：

```python
from larklens import analyze

report = analyze("performance.mp4")
report = analyze("live.mp4", reference="studio.mp3")
report = analyze("BV123411m77L", backend="spleeter")
```

## 异常

- `FileNotFoundError`：输入或媒体文件不存在
- `MediaError`：媒体下载、解码失败
- `BackendUnavailableError`：分离后端不可用
- `SeparationError`：分离过程失败
- `ValueError`：未知后端或无效参数
