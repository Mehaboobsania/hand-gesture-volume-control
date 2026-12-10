from __future__ import annotations

import builtins
import math
import sys
from typing import Any

import pytest

import hand_gesture_volume_control.audio as audio
from hand_gesture_volume_control.audio import GestureVolumeError, MasterVolume


class FakeEndpoint:
    """Records calls only; does not touch Windows or system volume."""

    def __init__(
        self,
        *,
        scalar: float | None = None,
        level_db: float | None = None,
    ) -> None:
        self.set_levels: list[float] = []
        self.scalar = scalar
        self.level_db = level_db
        self.set_scalar_calls = 0
        self.set_mute_calls = 0

    def SetMasterVolumeLevel(self, level: float, event_context: Any) -> None:  # noqa: N802 - PyCaw API
        self.set_levels.append(float(level))
        # Never call real COM; no actual volume changes.
        self.level_db = float(level)

    def SetMasterVolumeLevelScalar(self, scalar: float, event_context: Any) -> None:  # noqa: N802
        self.set_scalar_calls += 1
        raise AssertionError("This app preserves dB SetMasterVolumeLevel; scalar writes are not used")

    def SetMute(self, mute: bool, event_context: Any) -> None:  # noqa: N802
        self.set_mute_calls += 1
        raise AssertionError("No mute changes")

    def GetMasterVolumeLevel(self) -> float:  # noqa: N802
        if self.level_db is None:
            raise RuntimeError("no level in fake")
        return self.level_db

    def GetMasterVolumeLevelScalar(self) -> float:  # noqa: N802
        if self.scalar is None:
            raise RuntimeError("no scalar in fake")
        return self.scalar

    def GetVolumeRange(self) -> tuple[float, float, float]:  # noqa: N802
        return (-65.25, 0.0, 0.1)


def make_volume(endpoint: FakeEndpoint | None = None, vol_min=-65.25, vol_max=0.0) -> MasterVolume:
    return MasterVolume(endpoint=endpoint or FakeEndpoint(), vol_min=vol_min, vol_max=vol_max)


def test_master_volume_set_level_db_clamps_lower_upper_and_inside():
    endpoint = FakeEndpoint()
    volume = make_volume(endpoint, vol_min=-60.0, vol_max=-6.0)

    assert volume.set_level_db(-100.0) == -60.0
    assert volume.set_level_db(0.0) == -6.0
    assert volume.set_level_db(-30.0) == -30.0
    assert volume.set_level_db(-60.0) == -60.0       # boundary
    assert volume.set_level_db(-6.0) == -6.0         # boundary
    assert endpoint.set_levels == [-60.0, -6.0, -30.0, -60.0, -6.0]
    assert endpoint.set_scalar_calls == 0
    assert endpoint.set_mute_calls == 0


def test_master_volume_set_master_volume_level_alias_clamps():
    endpoint = FakeEndpoint()
    volume = make_volume(endpoint, vol_min=-65.0, vol_max=0.0)
    assert volume.set_master_volume_level(5) == 0
    assert endpoint.set_levels == [0]


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf, None, "x", True])
def test_master_volume_rejects_invalid_level_without_touching_endpoint(bad):
    endpoint = FakeEndpoint()
    volume = make_volume(endpoint)
    with pytest.raises(GestureVolumeError):
        volume.set_level_db(bad)
    assert endpoint.set_levels == []


@pytest.mark.parametrize(
    ("vol_min", "vol_max"),
    [
        (0, -1),
        (0, 0),
        (1, 1),
        (1, 0),
        (math.nan, 0),
        (0, math.inf),
        (-math.inf, 0),
        (0, math.nan),
    ],
)
def test_master_volume_rejects_invalid_ranges(vol_min, vol_max):
    with pytest.raises(GestureVolumeError):
        make_volume(vol_min=vol_min, vol_max=vol_max)


def test_master_volume_get_percent_prefers_scalar_and_clamps_display():
    volume = make_volume(FakeEndpoint(scalar=0.25))
    assert volume.get_percent() == pytest.approx(25.0)

    assert make_volume(FakeEndpoint(scalar=-0.5)).get_percent() == 0
    assert make_volume(FakeEndpoint(scalar=1.5)).get_percent() == 100
    assert make_volume(FakeEndpoint(scalar=0)).get_percent() == 0
    assert make_volume(FakeEndpoint(scalar=1)).get_percent() == 100


def test_master_volume_get_percent_falls_back_to_db_range():
    vol_min, vol_max = -60.0, -6.0
    midpoint = (vol_min + vol_max) / 2
    volume = make_volume(FakeEndpoint(level_db=midpoint), vol_min=vol_min, vol_max=vol_max)
    # Fake has GetMasterVolumeLevelScalar but it raises; fall back to dB.
    assert volume.get_percent() == pytest.approx(50.0)


def test_master_volume_get_level_db_and_unknown_readouts():
    assert make_volume(FakeEndpoint(level_db=-23.5)).get_level_db() == -23.5
    assert make_volume(FakeEndpoint()).get_level_db() is None
    assert make_volume(FakeEndpoint(scalar=0.5)).get_percent() == 50
    assert make_volume(FakeEndpoint()).get_percent() is None


def test_module_import_does_not_require_windows_pycaw_or_audio():
    # This test module imported audio without opening audio; unsupported
    # platforms can import pure module safely.  Subprocess checks cover a
    # clean interpreter without optional packages.
    assert audio.WINDOWS_ONLY_MESSAGE
    assert audio.GestureVolumeError


def test_check_windows_friendly_error(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(audio.os, "name", "posix")
    with pytest.raises(GestureVolumeError) as exc_info:
        audio.check_windows()
    message = str(exc_info.value)
    assert "Windows" in message
    assert "webcam" in message
    assert "mic" in message or "microphone" in message
    assert "speaker" in message or "audio output" in message


def test_check_windows_on_windows(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(audio.os, "name", "nt")
    audio.check_windows()


def test_build_volume_control_unsupported_platform_friendly(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(audio.os, "name", "posix")
    with pytest.raises(GestureVolumeError, match="Windows"):
        audio.build_volume_control()


def test_build_volume_control_missing_comtypes_friendly(monkeypatch):
    monkeypatch.setattr(audio, "check_windows", lambda: None)
    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "comtypes" or name.startswith("comtypes."):
            raise ImportError("No module named comtypes")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    with pytest.raises(GestureVolumeError) as exc_info:
        audio.build_volume_control()
    message = str(exc_info.value)
    assert "comtypes" in message
    assert "pip install" in message
    assert "Windows" in message


def test_build_volume_control_missing_pycaw_friendly(monkeypatch):
    monkeypatch.setattr(audio, "check_windows", lambda: None)
    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "pycaw" or name.startswith("pycaw."):
            raise ImportError("No module named pycaw")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    with pytest.raises(GestureVolumeError) as exc_info:
        audio.build_volume_control()
    message = str(exc_info.value)
    assert "pycaw" in message
    assert "PyCaw" in message
    assert "pip install" in message


def test_build_volume_control_activation_failure_friendly(monkeypatch):
    monkeypatch.setattr(audio, "check_windows", lambda: None)
    # Bypass real COM; force failure at AudioUtilities.GetSpeakers in a fake pycaw.
    fake_pycaw = type(sys)("pycaw")
    fake_pycaw_pycaw = type(sys)("pycaw.pycaw")

    class FakeAudioUtilities:
        @staticmethod
        def GetSpeakers():  # noqa: N802
            raise OSError("no endpoint")

    class FakeIAudioEndpointVolume:
        _iid_ = object()

    fake_pycaw_pycaw.AudioUtilities = FakeAudioUtilities
    fake_pycaw_pycaw.IAudioEndpointVolume = FakeIAudioEndpointVolume
    monkeypatch.setitem(sys.modules, "pycaw", fake_pycaw)
    monkeypatch.setitem(sys.modules, "pycaw.pycaw", fake_pycaw_pycaw)

    with pytest.raises(GestureVolumeError) as exc_info:
        audio.build_volume_control()
    message = str(exc_info.value)
    assert "audio" in message.lower() or "volume" in message.lower()
    assert "Windows" in message or "speaker" in message
