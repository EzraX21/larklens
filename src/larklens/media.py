"""媒体输入处理: 从视频/音频提取 wav, 以及下载 B 站或直链视频

对外提供:
- extract_audio: 用 ffmpeg 把任意媒体文件转成 Praat/Spleeter 都能读的单声道 wav
- download_bilibili: 根据 BV 号或 B 站链接下载视频 (免登录的 html5 接口)
- prepare_source: 统一入口, 本地路径 / B 站链接 / 普通 URL 都走这里
"""

from __future__ import annotations

import atexit
import json
import logging
import re
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_TEMP_AUDIO_DIRS: list[Path] = []


def _cleanup_temp_audio_dirs() -> None:
    for directory in _TEMP_AUDIO_DIRS:
        shutil.rmtree(directory, ignore_errors=True)
    _TEMP_AUDIO_DIRS.clear()


atexit.register(_cleanup_temp_audio_dirs)

# B 站接口和 CDN 会校验 UA, 缺省 Python-urllib 的 UA 容易被 412 拒绝
_USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)
# BV 号固定以 BV 开头, 后跟 10 位字母数字
_BVID_PATTERN = re.compile(r"BV[0-9A-Za-z]{10}")


class MediaError(RuntimeError):
    """媒体下载或解码失败时抛出"""


def extract_bvid(text: str) -> str | None:
    """从链接或裸 BV 号中提取 BV 号, 找不到返回 None"""
    match = _BVID_PATTERN.search(text)
    return match.group(0) if match else None


def is_bilibili_source(text: str) -> bool:
    """判断输入是否指向 B 站视频"""
    if _BVID_PATTERN.fullmatch(text):
        return True
    if text.startswith(("http://", "https://")):
        return "bilibili.com" in text or "b23.tv" in text
    return text.startswith(("b23.tv/", "www.bilibili.com/", "bilibili.com/"))


def _require_ffmpeg() -> str:
    """确认系统里有 ffmpeg, 并返回可执行文件路径"""
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        raise MediaError("ffmpeg is required to read audio and video; install it and retry")
    return ffmpeg


def extract_audio(
    source: str | Path,
    output_dir: str | Path | None = None,
    *,
    sample_rate: int = 44100,
    mono: bool = True,
    filename: str = "audio.wav",
) -> Path:
    """用 ffmpeg 把视频或音频统一转成 16bit PCM wav

    参数:
        source: 本地视频/音频路径
        output_dir: 输出目录, 不传时新建临时目录
        sample_rate: 输出采样率, Spleeter 默认按 44100 Hz 处理
        mono: 是否混成单声道, Praat 基频分析只需要单声道
        filename: 输出文件名

    返回转换后的 wav 路径
    """
    path = Path(source).expanduser()
    if not path.exists():
        raise FileNotFoundError(f"media file not found: {path}")
    ffmpeg = _require_ffmpeg()
    if output_dir is None:
        out_dir = Path(tempfile.mkdtemp(prefix="larklens-audio-"))
        _TEMP_AUDIO_DIRS.append(out_dir)
    else:
        out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    output = out_dir / filename
    logger.info("extracting audio from %s to %s", path, output)
    # -vn 丢弃视频流, -ac 控制声道数, -ar 控制采样率, pcm_s16le 是 Praat 最稳的输入格式
    command = [
        ffmpeg,
        "-v",
        "error",
        "-y",
        "-i",
        str(path),
        "-vn",
        "-ac",
        "1" if mono else "2",
        "-ar",
        str(sample_rate),
        "-c:a",
        "pcm_s16le",
        str(output),
    ]
    completed = subprocess.run(command, capture_output=True, text=True)
    if completed.returncode != 0:
        raise MediaError(f"ffmpeg failed on {path}: {completed.stderr.strip()}")
    return output


def _open_url(url: str, *, referer: str | None = None, timeout: float = 30.0):
    headers = {"User-Agent": _USER_AGENT}
    if referer:
        headers["Referer"] = referer
    request = urllib.request.Request(url, headers=headers)
    return urllib.request.urlopen(request, timeout=timeout)


def _fetch_bytes(url: str, *, referer: str | None = None, timeout: float = 30.0) -> bytes:
    try:
        with _open_url(url, referer=referer, timeout=timeout) as response:
            return response.read()
    except (urllib.error.URLError, TimeoutError) as exc:
        raise MediaError(f"failed to fetch {url}: {exc}") from exc


def _fetch_json(url: str) -> dict[str, Any]:
    return json.loads(_fetch_bytes(url).decode("utf-8"))


def _download_to_file(
    url: str,
    output: Path,
    *,
    referer: str | None = None,
    timeout: float = 120.0,
) -> Path:
    partial = output.with_name(f"{output.name}.part")
    try:
        with _open_url(url, referer=referer, timeout=timeout) as response:
            with partial.open("wb") as handle:
                shutil.copyfileobj(response, handle, length=1024 * 1024)
        partial.replace(output)
    except (urllib.error.URLError, TimeoutError) as exc:
        partial.unlink(missing_ok=True)
        raise MediaError(f"failed to download {url}: {exc}") from exc
    except Exception:
        partial.unlink(missing_ok=True)
        raise
    return output


def _resolve_bvid(text: str) -> str | None:
    bvid = extract_bvid(text)
    if bvid is not None:
        return bvid
    if "b23.tv" not in text:
        return None
    url = text if text.startswith(("http://", "https://")) else f"https://{text}"
    try:
        with _open_url(url) as response:
            final_url = response.geturl()
            bvid = extract_bvid(final_url)
            if bvid is not None:
                return bvid
            body = response.read(200_000).decode("utf-8", errors="ignore")
    except (urllib.error.URLError, TimeoutError) as exc:
        raise MediaError(f"failed to resolve short link {url}: {exc}") from exc
    return extract_bvid(body)


def download_bilibili(
    url_or_bvid: str,
    dest_dir: str | Path,
    *,
    quality: int = 32,
) -> Path:
    """下载 B 站视频到本地, 返回 mp4 路径

    先调 view 接口拿 cid, 再调 html5 版 playurl 接口拿免签名视频流,
    下载流地址时必须带 Referer, 否则 CDN 会拒绝
    """
    bvid = _resolve_bvid(url_or_bvid)
    if bvid is None:
        raise MediaError(f"no BV id found in: {url_or_bvid}")
    logger.info("downloading bilibili video %s", bvid)
    # 第一步: view 接口返回标题, cid 等元数据
    view = _fetch_json(f"https://api.bilibili.com/x/web-interface/view?bvid={bvid}")
    if view.get("code") != 0:
        raise MediaError(f"bilibili view API failed for {bvid}: {view.get('message')}")
    data = view.get("data") or {}
    cid = data.get("cid")
    if cid is None:
        raise MediaError(f"bilibili view API returned no cid for {bvid}")
    # 第二步: platform=html5 的 playurl 接口不需要 wbi 签名, 返回单个 mp4 直链
    play = _fetch_json(
        "https://api.bilibili.com/x/player/playurl"
        f"?bvid={bvid}&cid={cid}&qn={quality}&fnval=1&platform=html5&high_quality=1"
    )
    if play.get("code") != 0:
        raise MediaError(f"bilibili playurl API failed for {bvid}: {play.get('message')}")
    durl = play.get("data", {}).get("durl") or []
    if not durl:
        raise MediaError(f"no playable stream returned for {bvid}")
    stream_url = durl[0].get("url") if isinstance(durl[0], dict) else None
    if not stream_url:
        raise MediaError(f"no playable stream url returned for {bvid}")
    out_dir = Path(dest_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    output = out_dir / f"{bvid}.mp4"
    return _download_to_file(stream_url, output, referer="https://www.bilibili.com")


def download_with_ytdlp(url: str, dest_dir: str | Path) -> Path:
    """用外部 yt-dlp 下载普通视频网站链接"""
    if shutil.which("yt-dlp") is None:
        raise MediaError(
            "direct URL downloads need yt-dlp; install it with `pip install yt-dlp` or pass a local file"
        )
    out_dir = Path(dest_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    session_dir = Path(tempfile.mkdtemp(prefix="ytdlp-", dir=out_dir))
    logger.info("downloading %s with yt-dlp", url)
    completed = subprocess.run(
        ["yt-dlp", "--no-playlist", "-o", str(session_dir / "%(id)s.%(ext)s"), url],
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        shutil.rmtree(session_dir, ignore_errors=True)
        raise MediaError(f"yt-dlp failed on {url}: {completed.stderr.strip()}")
    files = [path for path in session_dir.iterdir() if path.is_file() and path.suffix != ".part"]
    if not files:
        shutil.rmtree(session_dir, ignore_errors=True)
        raise MediaError(f"yt-dlp produced no file for {url}")
    files.sort(key=lambda path: path.stat().st_mtime)
    return files[-1]


def prepare_source(source: str | Path, workdir: str | Path) -> Path:
    """把任意输入统一成本地媒体文件路径

    支持本地路径, B 站链接/BV 号, 以及需要 yt-dlp 的普通 URL
    """
    if isinstance(source, Path):
        path = source.expanduser()
        if not path.exists():
            raise FileNotFoundError(f"source not found: {path}")
        return path
    text = str(source)
    path = Path(text).expanduser()
    if path.exists():
        return path
    if is_bilibili_source(text):
        return download_bilibili(text, workdir)
    if text.startswith(("http://", "https://")):
        return download_with_ytdlp(text, workdir)
    raise FileNotFoundError(f"source not found: {path}")
