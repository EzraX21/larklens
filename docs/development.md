# 开发与发布

## 本地开发环境

```bash
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -e ".[test]"
.venv/bin/python -m pytest -q
basedpyright
```

也可以直接使用 `uv run`：

```bash
uv run --extra test pytest -q
basedpyright src tests
```

## 测试

测试位于 `tests/`：

| 文件 | 覆盖内容 |
| --- | --- |
| `test_analyzer.py` | 端到端分析、假唱比对、CLI、配置覆盖、进度回调、日志 |
| `test_lipsync.py` | DTW 对齐、相同/不同/空轨迹判定、匹配去重 |
| `test_metrics.py` | 音符切分、颤音检测、唱功指标、修音检测、边界情况 |
| `test_pitch.py` | 基频提取、`PitchContour` 辅助方法、绘图依赖提示 |
| `test_media.py` | B 站短链解析、流式下载、yt-dlp 目录隔离、错误清理 |
| `test_separation.py` | 后端解析、回退规则、`none` 后端透传 |

测试使用合成音频和合成基频轨迹，不依赖真实录音。CI 会额外安装 `ffmpeg`。

## 类型检查

项目使用 `basedpyright`，配置见 `pyrightconfig.json`：

```bash
basedpyright src tests
```

## 持续集成

`.github/workflows/ci.yml` 在推送到 `main` 和 PR 时运行：

- Python 3.10、3.11、3.12、3.13 矩阵测试
- 类型检查
- 构建 sdist/wheel 并执行 `twine check`

## 发布流程

`.github/workflows/publish.yml` 在 GitHub Release 发布时运行：

1. 构建 sdist 和 wheel；
2. 上传构建产物；
3. 通过 PyPI Trusted Publishing 发布。

发布新版本前更新版本号：

- `pyproject.toml` 的 `version`
- `src/larklens/__init__.py` 的 `__version__`

然后提交、打 tag、创建 GitHub Release。

## 文档部署

文档使用 MkDocs Material，源文件在 `docs/`，配置在 `mkdocs.yml`。本地预览：

```bash
uv run --with mkdocs-material mkdocs serve
```

构建：

```bash
uv run --with mkdocs-material mkdocs build --strict
```

`.github/workflows/docs.yml` 会在 `docs/`、`mkdocs.yml` 或工作流文件变更时构建并部署到 GitHub Pages。
