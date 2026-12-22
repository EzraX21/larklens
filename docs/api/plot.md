# plot API

模块：`larklens.plot`

绘图依赖 `matplotlib`，安装方式：

```bash
pip install "larklens[plot]"
```

未安装 matplotlib 时调用绘图函数会抛出 `ImportError`，并提示安装 `larklens[plot]`。

## `plot_pitch_contour()`

```python
def plot_pitch_contour(
    contour: PitchContour,
    *,
    ax=None,
    title: str | None = None,
    show_intensity: bool = True,
    semitone_lines: bool = True,
    fmin: float | None = None,
    fmax: float | None = None,
    figsize: tuple[float, float] = (10, 4),
    color: str = "#1f77b4",
    point_size: float = 4.0,
)
```

绘制基频散点图，返回 matplotlib Figure。

- 右轴：基频（Hz），蓝色散点为每帧基频，青色水平线为标准半音参考线
- 左轴：归一化到 0..1 的强度曲线
- 未指定 `fmin` / `fmax` 时按实际基频自动留出边界
- `ax` 不为空时绘制到指定坐标轴

## `plot_report()`

```python
def plot_report(
    report,
    path: str | Path | None = None,
    *,
    figsize: tuple[float, float] = (12, 4.5),
    **kwargs: Any,
)
```

根据 `AnalysisReport` 绘制基频图，标题自动带上唱功分、修音结论和假唱结论。传入 `path` 时保存图片（`dpi=150`，`bbox_inches="tight"`），返回 Figure。

示例：

```python
report = analyze("performance.mp4")
fig = report.plot("pitch.png")
```
