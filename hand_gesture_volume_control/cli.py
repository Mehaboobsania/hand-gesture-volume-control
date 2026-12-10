"""Command-line interface for hand-gesture volume control."""

from __future__ import annotations

import argparse
import math
import sys
from collections.abc import Sequence

from .app import SessionConfig, run_session
from .audio import GestureVolumeError
from .core import MAX_DISTANCE, MIN_DISTANCE

class CliArgumentError(GestureVolumeError):
    """Invalid command-line arguments; CLI prints friendly usage error."""


class FriendlyArgumentParser(argparse.ArgumentParser):
    """Argparse that returns friendly GestureVolumeError instead of printing+exiting on errors."""

    def error(self, message: str) -> None:  # type: ignore[override]
        raise CliArgumentError(message)


PROGRAM_DESCRIPTION = (
    "Real-time webcam hand-gesture master volume control. Original project: "
    "https://github.com/Mizbanausheen/hand-gesture-volume-control . "
    "Windows + PyCaw audio; webcam + MediaPipe + OpenCV; thumb-to-index "
    "distance mapped from [min-distance, max-distance] to speaker [volMin, "
    "volMax]. Defaults preserve original [30, 250] pixels; mirror preview; "
    "q / ESC quit; KeyboardInterrupt cancels."
)


def _non_negative_int(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"expected an integer, got {value!r}") from exc
    if parsed < 0:
        raise argparse.ArgumentTypeError(f"must be >= 0, got {parsed}")
    return parsed


def _finite_float(value: str) -> float:
    try:
        parsed = float(value)
    except (ValueError, OverflowError) as exc:
        raise argparse.ArgumentTypeError(f"expected a number, got {value!r}") from exc
    if not math.isfinite(parsed):
        raise argparse.ArgumentTypeError(f"must be finite, got {value!r}")
    return parsed


def build_parser() -> argparse.ArgumentParser:
    """Build CLI parser; no optional dependencies are imported."""
    parser = FriendlyArgumentParser(
        prog="python main.py",
        description=PROGRAM_DESCRIPTION,
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--camera",
        "--camera-index",
        dest="camera",
        type=_non_negative_int,
        default=0,
        metavar="INDEX",
        help="Webcam/camera index (0 is usually built-in; try 1, 2, ...).",
    )
    parser.add_argument(
        "--min-distance",
        type=_finite_float,
        default=MIN_DISTANCE,
        metavar="PX",
        help="Thumb-to-index pixel distance mapped to minimum volume.",
    )
    parser.add_argument(
        "--max-distance",
        type=_finite_float,
        default=MAX_DISTANCE,
        metavar="PX",
        help="Thumb-to-index pixel distance mapped to maximum volume.",
    )
    parser.add_argument(
        "--smoothing",
        type=_finite_float,
        default=0.0,
        metavar="0..1",
        help=(
            "Optional exponential smoothing strength; 0 disables, 1 holds "
            "previous target, values blend previous + current."
        ),
    )
    parser.add_argument(
        "--mirror",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Mirror webcam preview + tracking horizontally; use --no-mirror to disable.",
    )
    parser.add_argument(
        "--no-preview",
        action="store_true",
        default=False,
        help="Do not create/render an OpenCV preview window; print status lines.",
    )
    return parser


def config_from_args(args: argparse.Namespace) -> SessionConfig:
    """Validate parsed args into SessionConfig; friendly GestureVolumeError."""
    return SessionConfig(
        camera=args.camera,
        min_distance=args.min_distance,
        max_distance=args.max_distance,
        smoothing=args.smoothing,
        mirror=args.mirror,
        preview=not args.no_preview,
    ).validated()


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point. Returns process exit code; prints friendly errors."""
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
        config = config_from_args(args)
        run_session(config)
        return 0
    except SystemExit as exc:
        # ``--help`` / ``--version`` style argparse exits; errors are routed
        # through CliArgumentError below.  Keep direct main() callers friendly.
        if exc.code in (None, 0):
            return 0
        return int(exc.code) if isinstance(exc.code, int) else 1
    except CliArgumentError as exc:
        print(f"Error: invalid arguments: {exc}", file=sys.stderr)
        print("Try `python main.py --help`.", file=sys.stderr)
        return 2
    except GestureVolumeError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nInterrupted; camera/MediaPipe/windows cleanup attempted.", file=sys.stderr)
        return 0
    except ValueError as exc:
        print(f"Error: invalid value: {exc}", file=sys.stderr)
        return 2


def console_main() -> None:
    """Setuptools/pyproject console entry point."""
    raise SystemExit(main())


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
