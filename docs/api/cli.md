# cli API

模块：`larklens.cli`

命令行入口：

```bash
larklens <command> [options]
```

## `larklens analyze`

```text
larklens analyze INPUT
    [--reference REFERENCE]
    [--backend {auto,spleeter,demucs,none}]
    [--fmin FMIN]
    [--fmax FMAX]
    [--plot PLOT]
    [--json JSON_PATH]
    [--keep-workdir]
    [--workdir WORKDIR]
    [--verbose]
```

| 参数 | 说明 |
| --- | --- |
| `INPUT` | 本地视频/音频文件、B 站链接/BV 号/`b23.tv` 短链，或普通视频链接 |
| `--reference`, `-r` | 参考版本（原唱/录音室版），用于假唱比对 |
| `--backend` | 分离后端，默认 `auto`，可选值来自 `SEPARATORS` |
| `--fmin` | 基频下限，默认 `75.0` Hz |
| `--fmax` | 基频上限，默认 `1100.0` Hz |
| `--plot` | 保存基频散点图到指定路径 |
| `--json` | 保存完整报告 JSON 到指定路径 |
| `--keep-workdir` | 保留中间音频和分离结果 |
| `--workdir` | 指定中间文件目录 |
| `--verbose` | 把阶段日志输出到 stderr |

行为：

1. 构建 `AnalysisConfig` 并调用 `VocalAnalyzer.analyze()`；
2. 打印 `report.summary()`；
3. 按需保存图片和 JSON；
4. 成功返回退出码 `0`，异常时向 stderr 打印 `error: ...` 并返回退出码 `1`。

## `larklens separate`

```text
larklens separate INPUT
    [--backend {auto,spleeter,demucs,none}]
    [-o OUTPUT]
    [--verbose]
```

| 参数 | 说明 |
| --- | --- |
| `INPUT` | 本地视频/音频文件、B 站链接/BV 号，或普通视频链接 |
| `--backend` | 分离后端，默认 `auto` |
| `-o`, `--output` | 输出目录，默认 `.` |
| `--verbose` | 把阶段日志输出到 stderr |

输出结构：

```text
<output>/
├── source/   # 从网络下载的媒体（本地输入不创建）
├── audio/    # 提取的 audio.wav
└── stems/    # 分离结果
```

## 编程调用

```python
from larklens.cli import main

exit_code = main(["analyze", "performance.mp4", "--backend", "none"])
```
