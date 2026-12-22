"""命令行入口: larklens analyze / larklens separate

analyze 子命令跑完整分析并打印文本报告, 可选保存图片和 JSON
separate 子命令只做人声分离
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from .analyzer import AnalysisConfig, VocalAnalyzer
from .media import extract_audio, prepare_source
from .separation import SEPARATORS, separate_vocals


def _build_parser() -> argparse.ArgumentParser:
    """构建参数解析器, --backend 的可选值直接来自后端注册表"""
    parser = argparse.ArgumentParser(
        prog="larklens",
        description="Analyze singing skill, pitch correction and lip-sync from a performance video or audio file.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    analyze_parser = subparsers.add_parser("analyze", help="extract pitch contour and print a singing report")
    analyze_parser.add_argument("input", help="local video/audio file, bilibili URL/BV id, or direct URL")
    analyze_parser.add_argument("--reference", "-r", help="reference (studio) recording for the lip-sync check")
    analyze_parser.add_argument("--backend", choices=["auto", *SEPARATORS], default="auto")
    analyze_parser.add_argument("--fmin", type=float, default=75.0, help="lowest pitch to track in Hz")
    analyze_parser.add_argument("--fmax", type=float, default=1100.0, help="highest pitch to track in Hz")
    analyze_parser.add_argument("--plot", help="save a pitch contour plot to this path")
    analyze_parser.add_argument("--json", dest="json_path", help="save the full report as JSON")
    analyze_parser.add_argument("--keep-workdir", action="store_true", help="keep intermediate audio and stems")
    analyze_parser.add_argument("--workdir", help="directory for intermediate files")
    analyze_parser.add_argument("--verbose", action="store_true", help="print stage logs to stderr")

    separate_parser = subparsers.add_parser("separate", help="extract vocals from a media file")
    separate_parser.add_argument("input", help="local video/audio file, bilibili URL/BV id, or direct URL")
    separate_parser.add_argument("--backend", choices=["auto", *SEPARATORS], default="auto")
    separate_parser.add_argument("-o", "--output", default=".", help="output directory for stems")
    separate_parser.add_argument("--verbose", action="store_true", help="print stage logs to stderr")
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI 主函数, 返回进程退出码 0/1"""
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.verbose:
        logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    try:
        if args.command == "analyze":
            config = AnalysisConfig(
                backend=args.backend,
                fmin=args.fmin,
                fmax=args.fmax,
                keep_workdir=args.keep_workdir,
            )
            report = VocalAnalyzer(config).analyze(
                args.input, reference=args.reference, workdir=args.workdir
            )
            print(report.summary())
            if args.plot:
                report.plot(args.plot)
                print(f"plot saved to {args.plot}")
            if args.json_path:
                report.save_json(args.json_path)
                print(f"json saved to {args.json_path}")
            return 0
        # separate 子命令: 先从视频里提音频, 再分离人声
        output_dir = Path(args.output)
        source = prepare_source(args.input, output_dir / "source")
        audio = extract_audio(source, output_dir=output_dir / "audio")
        result = separate_vocals(audio, backend=args.backend, output_dir=output_dir / "stems")
        print(f"backend: {result.backend}")
        print(f"vocals: {result.vocals}")
        if result.accompaniment is not None:
            print(f"accompaniment: {result.accompaniment}")
        return 0
    except Exception as exc:
        # 命令行不打印 traceback, 只给一行错误信息
        print(f"error: {exc}", file=sys.stderr)
        return 1
