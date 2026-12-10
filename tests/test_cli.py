from __future__ import annotations

import math
import subprocess
import sys
from pathlib import Path

import pytest

import hand_gesture_volume_control.cli as cli
from hand_gesture_volume_control import SessionConfig
from hand_gesture_volume_control.audio import GestureVolumeError

ROOT = Path(__file__).resolve().parents[1]


def test_parser_defaults_preserve_original_and_add_optional_features():
    args = cli.build_parser().parse_args([])
    cfg = cli.config_from_args(args)
    assert isinstance(cfg, SessionConfig)
    assert cfg.camera == 0
    assert cfg.min_distance == 30.0
    assert cfg.max_distance == 250.0
    assert cfg.smoothing == 0.0
    assert cfg.mirror is True
    assert cfg.preview is True


def test_cli_args_camera_distance_smoothing_mirror_no_preview():
    args = cli.build_parser().parse_args(
        [
            "--camera", "2",
            "--min-distance", "40",
            "--max-distance", "240",
            "--smoothing", "0.35",
            "--mirror",
            "--no-preview",
        ]
    )
    cfg = cli.config_from_args(args)
    assert cfg.camera == 2
    assert cfg.min_distance == 40.0
    assert cfg.max_distance == 240.0
    assert cfg.smoothing == pytest.approx(0.35)
    assert cfg.mirror is True
    assert cfg.preview is False


def test_cli_camera_alias_and_no_mirror():
    args = cli.build_parser().parse_args(["--camera-index", "1", "--no-mirror"])
    cfg = cli.config_from_args(args)
    assert cfg.camera == 1
    assert cfg.mirror is False


def test_main_calls_run_session_with_config(monkeypatch):
    called: list[SessionConfig] = []

    def fake_run_session(config):
        called.append(config)

    monkeypatch.setattr(cli, "run_session", fake_run_session)
    rc = cli.main(
        [
            "--camera", "1",
            "--min-distance", "35",
            "--max-distance", "245",
            "--smoothing", "0.1",
            "--no-mirror",
            "--no-preview",
        ]
    )
    assert rc == 0
    assert called == [
        SessionConfig(
            camera=1,
            min_distance=35,
            max_distance=245,
            smoothing=0.1,
            mirror=False,
            preview=False,
        )
    ]


@pytest.mark.parametrize(
    "argv",
    [
        ["--min-distance", "300", "--max-distance", "30"],
        ["--min-distance", "30", "--max-distance", "30"],
        ["--min-distance", "-1", "--max-distance", "250"],
        ["--min-distance", "nan", "--max-distance", "250"],
        ["--max-distance", "inf"],
        ["--smoothing", "-0.1"],
        ["--smoothing", "1.1"],
        ["--smoothing", "nan"],
    ],
)
def test_main_friendly_invalid_ranges(monkeypatch, argv):
    called = False

    def fake_run_session(config):
        nonlocal called
        called = True

    monkeypatch.setattr(cli, "run_session", fake_run_session)
    rc = cli.main(argv)
    assert rc != 0
    assert called is False


def test_invalid_smoothing_message(monkeypatch, capsys):
    monkeypatch.setattr(cli, "run_session", lambda config: None)
    rc = cli.main(["--smoothing", "1.5"])
    err = capsys.readouterr().err
    assert rc != 0
    assert "smoothing" in err
    assert "between 0 and 1" in err


def test_min_max_message(monkeypatch, capsys):
    monkeypatch.setattr(cli, "run_session", lambda config: None)
    rc = cli.main(["--min-distance", "300", "--max-distance", "30"])
    err = capsys.readouterr().err
    assert rc != 0
    assert "min_distance" in err
    assert "max_distance" in err


@pytest.mark.parametrize("bad", ["-1", "x", "1.5"])
def test_camera_invalid_type_or_value(bad, monkeypatch, capsys):
    monkeypatch.setattr(cli, "run_session", lambda config: None)
    rc = cli.main(["--camera", bad])
    assert rc == 2
    err = capsys.readouterr().err
    assert "Error: invalid arguments" in err
    assert "Traceback" not in err


def test_camera_negative_rejected_before_run(monkeypatch, capsys):
    # _non_negative_int rejects negative at argparse stage.
    called = False

    def fake_run_session(config):
        nonlocal called
        called = True

    monkeypatch.setattr(cli, "run_session", fake_run_session)
    rc = cli.main(["--camera", "-1"])
    assert rc != 0
    assert called is False
    assert "must be >= 0" in capsys.readouterr().err


def test_main_friendly_error_return_not_traceback(monkeypatch, capsys):
    def fail(config):
        raise GestureVolumeError("Missing MediaPipe; pip install mediapipe")

    monkeypatch.setattr(cli, "run_session", fail)
    rc = cli.main([])
    err = capsys.readouterr().err
    assert rc == 1
    assert err.startswith("Error: Missing MediaPipe")
    assert "Traceback" not in err


def test_main_keyboard_interrupt_graceful(monkeypatch, capsys):
    def interrupt(config):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "run_session", interrupt)
    rc = cli.main([])
    err = capsys.readouterr().err
    assert rc == 0
    assert "Interrupted" in err
    assert "cleanup" in err


def test_main_value_error_friendly(monkeypatch, capsys):
    def bad(config):
        raise ValueError("bad number")

    monkeypatch.setattr(cli, "run_session", bad)
    rc = cli.main([])
    assert rc == 2
    assert "bad number" in capsys.readouterr().err


# ------------------------- actual module entry points ----------------------

def run_python(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-B", *args],
        cwd=ROOT,
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )


@pytest.mark.parametrize(
    "args",
    [
        ["main.py", "--help"],
        ["-m", "main", "--help"],
        ["-m", "hand_gesture_volume_control", "--help"],
    ],
)
def test_python_main_and_module_help(args):
    result = run_python(args)
    assert result.returncode == 0, result.stderr
    assert "python main.py" in result.stdout
    assert "min-distance" in result.stdout
    assert "max-distance" in result.stdout
    assert "smoothing" in result.stdout
    assert "mirror" in result.stdout
    assert "no-preview" in result.stdout
    assert "camera" in result.stdout
    assert "Original project" in result.stdout or "original" in result.stdout.lower()


def test_clean_interpreter_static_imports_with_optional_deps_blocked():
    code = r"""
import builtins
real_import = builtins.__import__
blocked = {'cv2', 'mediapipe', 'numpy', 'comtypes', 'pycaw'}
def fake_import(name, *args, **kwargs):
    root = name.split('.')[0]
    if root in blocked:
        raise ImportError('blocked optional dependency: ' + name)
    return real_import(name, *args, **kwargs)
builtins.__import__ = fake_import
import main
import hand_gesture_volume_control
import hand_gesture_volume_control.cli
import hand_gesture_volume_control.app
import hand_gesture_volume_control.audio
import hand_gesture_volume_control.core
print('safe imports ok')
"""
    result = run_python(["-c", code])
    assert result.returncode == 0, result.stderr
    assert "safe imports ok" in result.stdout


def test_module_help_does_not_require_webcam_audio_or_system_volume(monkeypatch):
    monkeypatch.setattr(cli, "run_session", lambda config: (_ for _ in ()).throw(AssertionError("must not run")))
    result = run_python(["main.py", "--help"])
    assert result.returncode == 0
    assert "SetMasterVolumeLevel" not in result.stderr
