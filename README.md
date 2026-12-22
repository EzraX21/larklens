<p align="center">
  <a href="https://github.com/EzraX21/larklens/blob/main/assets/larklens.png">
    <img height="240px" src="https://raw.githubusercontent.com/EzraX21/larklens/main/assets/larklens.png" alt="larklens logo">
  </a>
</p>

<h1 align="center">larklens · 云雀镜</h1>

<p align="center">
  <a href="https://github.com/EzraX21/larklens/actions/workflows/ci.yml">
    <img alt="CI" src="https://github.com/EzraX21/larklens/actions/workflows/ci.yml/badge.svg">
  </a>
  <a href="https://pypi.org/project/larklens/">
    <img alt="PyPI" src="https://img.shields.io/pypi/v/larklens?style=flat">
  </a>
  <a href="https://pypi.org/project/larklens/">
    <img alt="Python versions" src="https://img.shields.io/pypi/pyversions/larklens?style=flat">
  </a>
  <a href="https://github.com/EzraX21/larklens/releases/latest">
    <img alt="latest release" src="https://img.shields.io/github/release/EzraX21/larklens.svg">
  </a>
  <a href="https://ezrax21.github.io/larklens/">
    <img alt="docs" src="https://img.shields.io/badge/docs-GitHub%20Pages-blue?style=flat">
  </a>
</p>

## 简介

`larklens` 把「用软件分析唱功和假唱」的流程封装成一个开箱即用的 Python 包。

名字里的 lark 是云雀（最会唱歌的鸟之一），lens 是镜头：像云雀一样听音高，像镜头一样看清每一个音符。

方法来自 B 站视频《一眼就能看出唱功和假唱？用软件来分析一下跨年演唱会的歌手们！》（码农高天）：

1. 用 `ffmpeg` 从视频里提取音轨；
2. 用 **Spleeter** 把伴奏和人声分离；
3. 用 **Praat / Parselmouth** 提取人声的基频（F0）轨迹；
4. 从基频轨迹读取唱功信息（音准、音域、颤音、稳定度），并识别「修音/假唱」痕迹（音高被吸附到标准半音、长时间完全平直的基频线），也可以把现场版和原唱/参考版本的基频轨迹对齐比较。

## 功能

<img alt="larklens 基频散点图" src="https://raw.githubusercontent.com/EzraX21/larklens/main/assets/demo.png" align="right" width="500px"/>

* 一行代码分析本地视频/音频、B 站链接或 BV 号
* 人声分离：Spleeter（视频同款）/ Demucs / 不分离
* 基于 Praat 提取基频、强度和谐噪比，画出视频同款的基频散点图
* 唱功指标：音域、音准偏差、音高稳定度、颤音速率/幅度、谐噪比、启发式唱功分
* 修音检测：半音吸附率、完全平直段占比
* 假唱比对：现场版与参考版本的音符 DTW 对齐 + 音符内细微起伏相关性
* 命令行工具：`larklens analyze` / `larklens separate`
* 报告可导出为 JSON，图表可保存为图片

<br clear="right"/>

## 安装

需要系统里有 `ffmpeg`。

```bash
pip install larklens

# 需要绘制基频图时安装 matplotlib
pip install "larklens[plot]"

# 从源码安装
pip install -e .
```

可选的人声分离后端：

```bash
# 视频里用的 Spleeter（只支持 Python 3.10 / 3.11）
pip install "larklens[spleeter]"

# 备选：Demucs（支持更新的 Python）
pip install "larklens[demucs]"
```

> Spleeter 依赖 TensorFlow，官方只支持 Python < 3.12。Python 3.12+ 请使用 `demucs` 后端，或者先自己分离好人声，传 `backend="none"` 只分析人声文件。

## 快速开始

### 一行代码分析

```python
from larklens import analyze

report = analyze("performance.mp4")                 # 本地视频/音频
report = analyze("BV123411m77L")                    # B 站链接或 BV 号
report = analyze("live.mp4", reference="studio.mp3")  # 附带原唱做假唱比对

print(report.summary())
report.plot("pitch.png")                            # 生成基频散点图
report.save_json("report.json")
```

命令行同样可用：

```bash
larklens analyze performance.mp4 --plot pitch.png --json report.json
larklens analyze live.mp4 --reference studio.mp3
larklens analyze BV123411m77L --backend spleeter
larklens analyze performance.mp4 --verbose           # 输出各阶段日志
larklens separate performance.mp4 -o out/          # 只做人声分离
```

### 拆开用：只要某一步

```python
from larklens import extract_audio, separate_vocals, extract_pitch, plot_pitch_contour

audio = extract_audio("performance.mp4")            # ffmpeg 提取 wav
stems = separate_vocals(audio, backend="spleeter")  # stems.vocals / stems.accompaniment
contour = extract_pitch(stems.vocals)               # PitchContour：时间 + 基频 + 强度 + 谐噪比
plot_pitch_contour(contour, title="现场").savefig("pitch.png")
```

### 自定义分析器

```python
from larklens import VocalAnalyzer, AnalysisConfig

analyzer = VocalAnalyzer(AnalysisConfig(backend="spleeter", fmin=80, fmax=1000))
report = analyzer.analyze("live.mp4", reference="studio.mp3")
print(report.singing.vibrato_rate_hz)
print(report.tuning.verdict)
print(report.lip_sync.verdict if report.lip_sync else "未提供参考音频")
```

## 报告里有什么

`AnalysisReport` 包含：

- `contour`：`PitchContour`，逐帧基频（Hz，未发声为 NaN）、发声强度、强度（dB）、谐噪比（dB）；
- `notes`：切分出来的音符（起止时间、音高、相对标准半音的偏差、颤音参数）；
- `singing`：`SingingMetrics`
  - `pitch_range_semitones`：音域（5%–95% 分位，半音）
  - `intonation_error_cents`：音准偏差（音符中位数到最近半音的平均绝对偏差）
  - `pitch_stability_cents`：音符内去趋势后的基频波动（越小越稳）
  - `vibrato_rate_hz` / `vibrato_extent_cents` / `vibrato_ratio`：颤音频率、幅度、占比
  - `harmonicity_db`：谐噪比中位数（越低越「气声」）
  - `skill_score`：0–100 的启发式唱功分（公式见 `analyze_singing`，各分项在 `score_components` 里）
- `tuning`：`TuningMetrics`
  - `semitone_alignment_ratio`：基频落在标准半音 ±20 音分内的比例
  - `flat_run_ratio`：持续 ≥0.12 秒且波动 ≤3 音分的「完全平直段」占比（修音的典型痕迹）
  - `pitch_correction_score` / `verdict`：`natural` / `possibly_corrected` / `likely_corrected`
- `lip_sync`：`LipSyncResult`（只有传入 `reference` 时才有）
  - 把现场和参考的基频轨迹各自切成音符序列，用 DTW 对齐后比较：
    - 音符音高差中位数 `pitch_diff_cents`
    - 音符内部细微起伏（颤音、滑音）的相关系数 `contour_correlation`
  - `verdict`：`likely_playback`（音高和细节都几乎一致，疑似假唱/同一条音轨）、`likely_live`（音符相同但细节不同，像真唱）、`uncertain`

## 注意

- 唱功分、修音判断和假唱判断都是**启发式指标**，不是鉴定结论；音源质量、混响、伴奏残留都会影响基频提取。请结合基频图一起看。
- 分析原始混音时伴奏会干扰基频提取，建议使用 Spleeter / Demucs 先分离人声。
- 参考音频最好是同一首歌的原唱/录音室版本；不同编曲、不同调会降低匹配度。
- `analyze()` 默认把中间文件放在临时目录并在结束后清理；需要保留时传 `keep_workdir=True` 或 `workdir=...`。

## 开发

```bash
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -e ".[test]"
.venv/bin/python -m pytest -q
basedpyright
```

发布流程：在 GitHub 创建 Release 后，`publish.yml` 会构建并推送到 PyPI。
