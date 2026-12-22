"""人声分离后端的封装

视频里用的是 Spleeter, 这里把几种后端统一成同一个接口:
- SpleeterSeparator: 视频同款, 2stems 模型分出 vocals / accompaniment
- DemucsSeparator: 备选方案, 适合 Spleeter 装不上的新版本 Python
- PassthroughSeparator: 不做分离, 直接把人声文件当输入 (backend="none")

所有后端都返回 SeparationResult, 调用方不需要关心底层是哪个库
"""

from __future__ import annotations

import importlib.util
import logging
import os
import subprocess
import sys
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)


class BackendUnavailableError(RuntimeError):
    """请求的分离后端没有安装时抛出"""


class SeparationError(RuntimeError):
    """分离后端运行失败时抛出"""


@dataclass(frozen=True)
class SeparationResult:
    """分离结果: 人声路径, 伴奏路径 (可能为 None), 实际使用的后端名"""
    vocals: Path
    accompaniment: Path | None
    backend: str


class VocalSeparator(ABC):
    """人声分离后端的统一接口"""
    name: str

    @classmethod
    @abstractmethod
    def is_available(cls) -> bool:
        """后端依赖是否已安装"""

    @abstractmethod
    def separate(self, audio_path: Path, output_dir: Path) -> SeparationResult:
        """分离人声, 产物写到 output_dir"""


class SpleeterSeparator(VocalSeparator):
    """视频中使用的 Spleeter 后端, 依赖 tensorflow, 仅支持 Python < 3.12"""
    name = "spleeter"

    def __init__(self, model: str = "spleeter:2stems") -> None:
        self.model = model

    @classmethod
    def is_available(cls) -> bool:
        return importlib.util.find_spec("spleeter") is not None

    def separate(self, audio_path: Path, output_dir: Path) -> SeparationResult:
        if not self.is_available():
            raise BackendUnavailableError(
                "spleeter is not installed; run `pip install 'larklens[spleeter]'` on Python 3.10 or 3.11"
            )
        # 关闭 TensorFlow 的 INFO 日志, 避免刷屏
        os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")
        # spleeter 是可选依赖, 未安装时 pyright 无法解析, 运行前已由 is_available 检查
        from spleeter.separator import Separator  # pyright: ignore[reportMissingImports]

        out_dir = Path(output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        separator = Separator(self.model)
        # filename_format 固定输出结构为 <音频名>/vocals.wav 和 <音频名>/accompaniment.wav
        separator.separate_to_file(
            str(audio_path),
            str(out_dir),
            filename_format="{filename}/{instrument}.{codec}",
            codec="wav",
        )
        stem_dir = out_dir / audio_path.stem
        vocals = stem_dir / "vocals.wav"
        accompaniment = stem_dir / "accompaniment.wav"
        if not vocals.exists():
            raise SeparationError(f"spleeter produced no vocals stem at {vocals}")
        return SeparationResult(
            vocals=vocals,
            accompaniment=accompaniment if accompaniment.exists() else None,
            backend=self.name,
        )


class DemucsSeparator(VocalSeparator):
    """Demucs 后端, 通过子进程调用 python -m demucs.separate"""
    name = "demucs"

    def __init__(self, model: str = "htdemucs") -> None:
        self.model = model

    @classmethod
    def is_available(cls) -> bool:
        return importlib.util.find_spec("demucs") is not None

    def separate(self, audio_path: Path, output_dir: Path) -> SeparationResult:
        if not self.is_available():
            raise BackendUnavailableError("demucs is not installed; run `pip install 'larklens[demucs]'`")
        out_dir = Path(output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        # --two-stems vocals 只输出 vocals 和 no_vocals 两个文件, 省一半时间和磁盘
        completed = subprocess.run(
            [
                sys.executable,
                "-m",
                "demucs.separate",
                "-n",
                self.model,
                "--two-stems",
                "vocals",
                "-o",
                str(out_dir),
                str(audio_path),
            ],
            capture_output=True,
            text=True,
        )
        if completed.returncode != 0:
            raise SeparationError(f"demucs failed: {completed.stderr.strip()}")
        # demucs 的输出目录结构是 <out>/<model>/<音频名>/vocals.wav
        stem_dir = out_dir / self.model / audio_path.stem
        vocals = stem_dir / "vocals.wav"
        accompaniment = stem_dir / "no_vocals.wav"
        if not vocals.exists():
            raise SeparationError(f"demucs produced no vocals stem at {vocals}")
        return SeparationResult(
            vocals=vocals,
            accompaniment=accompaniment if accompaniment.exists() else None,
            backend=self.name,
        )


class PassthroughSeparator(VocalSeparator):
    """不做分离, 原样返回输入音频, 用于已经分离好的人声或测试"""
    name = "none"

    @classmethod
    def is_available(cls) -> bool:
        return True

    def separate(self, audio_path: Path, output_dir: Path) -> SeparationResult:
        return SeparationResult(vocals=Path(audio_path), accompaniment=None, backend=self.name)


# 后端注册表: 名字 -> 实现类, CLI 的 --backend 选项也从这里生成
SEPARATORS: dict[str, type[VocalSeparator]] = {
    "spleeter": SpleeterSeparator,
    "demucs": DemucsSeparator,
    "none": PassthroughSeparator,
}
# auto 模式的优先顺序: 视频同款的 Spleeter 优先, 装不上再用 Demucs
AUTO_ORDER = ("spleeter", "demucs")


def available_backends() -> list[str]:
    """返回当前环境里可直接使用的后端名字列表"""
    return [name for name, separator in SEPARATORS.items() if separator.is_available()]


def resolve_backend(backend: str) -> str:
    """把请求的后端名解析成实际可用的后端名, 不可用时给出安装提示"""
    if backend == "auto":
        for name in AUTO_ORDER:
            if SEPARATORS[name].is_available():
                return name
        # auto 不会悄悄退化成 none, 否则分析结果的含义会变 (混音 vs 人声)
        raise BackendUnavailableError(
            "no vocal separator is installed; install spleeter on Python 3.10/3.11 "
            "(`pip install 'larklens[spleeter]'`) or demucs (`pip install 'larklens[demucs]'`), "
            "or pass backend='none' to analyze the raw mix"
        )
    if backend not in SEPARATORS:
        raise ValueError(f"unknown separator backend: {backend!r}; choose from {sorted(SEPARATORS)}")
    if not SEPARATORS[backend].is_available():
        if backend == "spleeter" and sys.version_info >= (3, 12):
            raise BackendUnavailableError(
                "spleeter only supports Python < 3.12; use demucs "
                "(`pip install 'larklens[demucs]'`) or pass backend='none' to analyze the raw mix"
            )
        raise BackendUnavailableError(
            f"separator backend {backend!r} is not installed; see the optional dependencies in README"
        )
    return backend


def separate_vocals(
    audio_path: str | Path,
    *,
    backend: str = "auto",
    output_dir: str | Path | None = None,
) -> SeparationResult:
    """一行调用完成人声分离

    参数:
        audio_path: 已提取好的 wav 路径
        backend: auto / spleeter / demucs / none
        output_dir: 分离产物目录, 默认放在音频旁边的 stems/ 下
    """
    audio = Path(audio_path)
    if not audio.exists():
        raise FileNotFoundError(f"audio file not found: {audio}")
    name = resolve_backend(backend)
    logger.info("separating vocals with backend %s", name)
    out_dir = Path(output_dir) if output_dir is not None else audio.parent / "stems"
    return SEPARATORS[name]().separate(audio, out_dir)
