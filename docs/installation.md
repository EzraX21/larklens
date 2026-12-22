# 安装

## 环境要求

- Python `>= 3.10`（CI 覆盖 3.10、3.11、3.12、3.13）
- 系统可执行文件 `ffmpeg`，用于从视频/音频提取音轨
- 基础依赖：`numpy>=1.24`、`praat-parselmouth>=0.4.3`

## 安装包

```bash
pip install larklens
```

需要绘制基频图时安装绘图依赖：

```bash
pip install "larklens[plot]"
```

从源码安装：

```bash
pip install -e .
```

## 可选人声分离后端

```bash
# 视频里用的 Spleeter（只支持 Python 3.10 / 3.11）
pip install "larklens[spleeter]"

# 备选：Demucs（支持更新的 Python）
pip install "larklens[demucs]"
```

!!! note "Spleeter 与 Python 版本"
    Spleeter 依赖 TensorFlow，官方只支持 Python `< 3.12`。Python 3.12+ 请使用 `demucs` 后端，或者先自己分离好人声，传 `backend="none"` 只分析人声文件。

## 普通视频网站链接

本地文件、B 站链接/BV 号/`b23.tv` 短链不需要额外依赖。其他 `http(s)` 视频链接需要系统里有 `yt-dlp` 可执行文件：

```bash
pip install yt-dlp
```

## 依赖一览

| 类型 | 依赖 | 说明 |
| --- | --- | --- |
| 必需 | `numpy>=1.24` | 数值计算 |
| 必需 | `praat-parselmouth>=0.4.3` | Praat 基频、强度、谐噪比提取 |
| 系统 | `ffmpeg` | 媒体解码与音轨提取 |
| 可选 `plot` | `matplotlib>=3.7` | 绘制基频散点图 |
| 可选 `spleeter` | `spleeter>=2.4.0`（Python `< 3.12`） | Spleeter 人声分离 |
| 可选 `demucs` | `demucs>=4.0` | Demucs 人声分离 |
| 可选 `test` | `pytest>=8.0`、`matplotlib>=3.7` | 运行测试 |

## 验证安装

```bash
larklens --help
python -c "import larklens; print(larklens.__version__)"
```
