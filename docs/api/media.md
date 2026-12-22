# media API

模块：`larklens.media`

## `MediaError`

```python
class MediaError(RuntimeError): ...
```

媒体下载、解码或网络请求失败时抛出。

## `extract_audio()`

```python
def extract_audio(
    source: str | Path,
    output_dir: str | Path | None = None,
    *,
    sample_rate: int = 44100,
    mono: bool = True,
    filename: str = "audio.wav",
) -> Path: ...
```

使用 `ffmpeg` 把视频或音频统一转成 16bit PCM wav。

- 未传 `output_dir` 时新建临时目录，进程退出时通过 `atexit` 清理
- `mono=True` 时混成单声道
- 缺少 `ffmpeg` 或转换失败抛出 `MediaError`
- 输入文件不存在抛出 `FileNotFoundError`

## `prepare_source()`

```python
def prepare_source(source: str | Path, workdir: str | Path) -> Path: ...
```

把本地路径、B 站链接/BV 号/`b23.tv` 短链、普通 URL 统一成本地媒体文件路径。

处理顺序：

1. `Path` 输入或已存在的本地路径：直接返回；
2. B 站输入：调用 `download_bilibili()`；
3. `http://` / `https://`：调用 `download_with_ytdlp()`；
4. 其他情况抛出 `FileNotFoundError`。

## `download_bilibili()`

```python
def download_bilibili(
    url_or_bvid: str,
    dest_dir: str | Path,
    *,
    quality: int = 32,
) -> Path: ...
```

下载 B 站视频到 `dest_dir/<BV号>.mp4`：

1. 解析 BV 号；对 `b23.tv` 短链跟随跳转，必要时从页面正文提取；
2. 调用 `view` 接口获取 `cid`；
3. 调用 `platform=html5` 的 `playurl` 接口获取免签名视频流；
4. 流式写入 `<bvid>.mp4.part`，完成后原子替换；下载时携带 `Referer`。

失败时抛出 `MediaError`，并清理未完成的 `.part` 文件。

## `download_with_ytdlp()`

```python
def download_with_ytdlp(url: str, dest_dir: str | Path) -> Path: ...
```

调用系统里的 `yt-dlp` 可执行文件下载普通视频网站链接：

- 需要 `shutil.which("yt-dlp")` 找到可执行文件；
- 每次下载使用 `dest_dir` 下独立的 `ytdlp-*` 子目录，避免误选已有文件；
- 传入 `--no-playlist`，不展开播放列表；
- 失败或没有产物时清理子目录并抛出 `MediaError`。

## `extract_bvid()`

```python
def extract_bvid(text: str) -> str | None: ...
```

从文本中提取 `BV` 加 10 位字母数字的 BV 号，找不到返回 `None`。

## `is_bilibili_source()`

```python
def is_bilibili_source(text: str) -> bool: ...
```

判断输入是否为 B 站来源：裸 BV 号、带 `bilibili.com` / `b23.tv` 的 `http(s)` 链接，或无 scheme 的常见 B 站域名路径。
