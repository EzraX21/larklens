# larklens · 云雀镜

<p align="center">
  <img height="200px" src="https://raw.githubusercontent.com/EzraX21/larklens/main/assets/larklens.png" alt="larklens logo">
</p>

`larklens` 把「用软件分析唱功和假唱」的流程封装成一个开箱即用的 Python 包。

名字里的 lark 是云雀（最会唱歌的鸟之一），lens 是镜头：像云雀一样听音高，像镜头一样看清每一个音符。

方法来自 B 站视频《一眼就能看出唱功和假唱？用软件来分析一下跨年演唱会的歌手们！》（码农高天）：

1. 用 `ffmpeg` 从视频里提取音轨；
2. 用 **Spleeter** 把伴奏和人声分离；
3. 用 **Praat / Parselmouth** 提取人声的基频（F0）轨迹；
4. 从基频轨迹读取唱功信息（音准、音域、颤音、稳定度），并识别「修音/假唱」痕迹；
5. 可以把现场版和原唱/参考版本的基频轨迹对齐比较。

## 功能概览

- 一行代码分析本地视频/音频、B 站链接、BV 号或 `b23.tv` 短链
- 人声分离：Spleeter / Demucs / 不分离（`none`）
- 基于 Praat 提取基频、强度和谐噪比，绘制基频散点图
- 唱功指标：音域、音准偏差、音高稳定度、颤音、谐噪比、启发式唱功分
- 修音检测：半音吸附率、平直段占比
- 假唱比对：现场版与参考版本的音符 DTW 对齐 + 音符内细微起伏相关性
- 命令行工具：`larklens analyze` / `larklens separate`
- 报告导出 JSON、图表保存图片
- 阶段日志、进度回调、可选绘图依赖

## 快速开始

```python
from larklens import analyze

report = analyze("performance.mp4")
print(report.summary())
report.plot("pitch.png")
report.save_json("report.json")
```

更多示例见 [快速开始](quickstart.md)。

## 文档导航

- [安装](installation.md)：环境要求、可选依赖和安装方式
- [快速开始](quickstart.md)：一行分析、命令行、自定义分析器、拆开使用各层
- [架构与流程](architecture.md)：数据流、模块职责、临时目录与错误处理
- [配置与后端](configuration.md)：`AnalysisConfig` 参数、输入来源和分离后端解析
- [指标说明](metrics.md)：音符切分、唱功指标、修音检测和假唱比对规则
- API 参考：
  - [analyzer](api/analyzer.md)
  - [media](api/media.md)
  - [separation](api/separation.md)
  - [pitch](api/pitch.md)
  - [metrics](api/metrics.md)
  - [lipsync](api/lipsync.md)
  - [plot](api/plot.md)
  - [cli](api/cli.md)
- [开发与发布](development.md)：本地开发、测试、类型检查、发布和文档部署

## 注意

!!! warning "启发式指标"
    唱功分、修音判断和假唱判断都是**启发式指标**，不是鉴定结论。音源质量、混响、伴奏残留都会影响基频提取，请结合基频图一起看。

- 分析原始混音时伴奏会干扰基频提取，建议使用 Spleeter / Demucs 先分离人声。
- 参考音频最好是同一首歌的原唱/录音室版本；不同编曲、不同调会降低匹配度。
- `analyze()` 默认把中间文件放在临时目录并在结束后清理；需要保留时传 `keep_workdir=True` 或 `workdir=...`。
