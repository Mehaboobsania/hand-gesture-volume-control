"""Windows-only master-volume backend (PyCaw + COM).

Importing this module never requires Windows, PyCaw, comtypes, or an audio
device.  Third-party imports happen lazily inside :func:`build_volume_control`
only when a real session is started.  Nothing at import time reads or changes
system volume.

Scope honesty: actual master-volume control is supported only on Windows with
working COM audio endpoint access (``pycaw`` + ``comtypes``) and an active
output device.  No system volume is changed by importing helpers or by tests.
"""

from __future__ import annotations

import math
import os
import sys
from dataclasses import dataclass
from typing import Any

from .core import clamp

WINDOWS_ONLY_MESSAGE = (
    "Master volume control requires Windows. PyCaw/COM "
    "IAudioEndpointVolume (used for master volume) is Windows-only in this "
    "app; pure helpers and automated tests run anywhere, but starting a "
    "real volume-control session needs Windows, a webcam, a mic if your "
    "setup needs one, and a working speaker/audio output device."
)

PYCAW_INSTALL_HINT = (
    "On Windows, install PyCaw + comtypes with `pip install pycaw comtypes`, "
    "check that `pycaw.pycaw` imports, and make sure a working speaker / "
    "audio output endpoint is enabled. This app does not fall back to "
    "changing microphone volume."
)

__all__ = [
    "MasterVolume",
    "GestureVolumeError",
    "PYCAW_INSTALL_HINT",
    "WINDOWS_ONLY_MESSAGE",
    "build_volume_control",
    "check_windows",
    "require_windows",
]


class GestureVolumeError(RuntimeError):
    """User-facing error with an actionable, non-crash message."""


def check_windows() -> None:
    """Raise a friendly error unless this is a Windows runtime."""
    if sys.platform != "win32" or os.name != "nt":
        raise GestureVolumeError(
            WINDOWS_ONLY_MESSAGE + f" Detected platform: {sys.platform!r}."
        )


# Alias.
require_windows = check_windows


@dataclass
class MasterVolume:
    """Thin clamped wrapper around PyCaw ``IAudioEndpointVolume``.

    ``vol_min`` / ``vol_max`` come from the device's own
    ``GetVolumeRange()[:2]`` (decibels).  Nothing is invented.  Levels passed
    to :meth:`set_level_db` are clamped into ``[vol_min, vol_max]`` before
    calling ``SetMasterVolumeLevel`` (the original project's API), matching
    the original intent while protecting against out-of-range values.
    """

    endpoint: Any
    vol_min: float
    vol_max: float

    def __post_init__(self) -> None:
        if isinstance(self.vol_min, bool) or isinstance(self.vol_max, bool):
            raise GestureVolumeError(
                f"Audio volume range from Windows is not numeric: "
                f"{self.vol_min!r}, {self.vol_max!r}"
            )
        try:
            vol_min = float(self.vol_min)
            vol_max = float(self.vol_max)
        except (TypeError, ValueError, OverflowError) as exc:
            raise GestureVolumeError(
                f"Audio volume range from Windows is not numeric: "
                f"{self.vol_min!r}, {self.vol_max!r}"
            ) from exc
        if not (math.isfinite(vol_min) and math.isfinite(vol_max)):
            raise GestureVolumeError(
                f"Audio volume range from Windows is not finite: {vol_min}, {vol_max}"
            )
        if vol_min >= vol_max:
            raise GestureVolumeError(
                "Audio volume range from Windows is invalid: "
                f"vol_min={vol_min}, vol_max={vol_max}; need vol_min < vol_max."
            )
        self.vol_min = vol_min
        self.vol_max = vol_max

    # -- writes -------------------------------------------------------
    def set_level_db(self, level_db: float) -> float:
        """Set master volume to *level_db* (clamped); return applied level."""
        if isinstance(level_db, bool):
            raise GestureVolumeError(
                f"Requested volume level is not numeric: {level_db!r}"
            )
        try:
            requested = float(level_db)
        except (TypeError, ValueError, OverflowError) as exc:
            raise GestureVolumeError(
                f"Requested volume level is not numeric: {level_db!r}"
            ) from exc
        if not math.isfinite(requested):
            raise GestureVolumeError(
                f"Requested volume level is not finite: {level_db!r}"
            )
        applied = clamp(requested, self.vol_min, self.vol_max)
        try:
            self.endpoint.SetMasterVolumeLevel(applied, None)
        except Exception as exc:  # COM errors vary; present a friendly one.
            raise GestureVolumeError(
                "Windows rejected the volume change. Check that a speaker / "
                "audio output device is connected and enabled, no exclusive "
                f"audio app is blocking it, and PyCaw/COM works. ({exc})"
            ) from exc
        return applied

    # Original project name used SetMasterVolumeLevel directly; this alias
    # keeps callers explicit.  No scalar percent API is used, to preserve
    # original dB-level behavior.
    def set_master_volume_level(self, level_db: float) -> float:
        return self.set_level_db(level_db)

    # -- reads (best effort; readouts never crash the session) --------
    def get_level_db(self) -> float | None:
        """Current master volume in dB, or ``None`` if Windows can't say."""
        try:
            value = float(self.endpoint.GetMasterVolumeLevel())
        except Exception:
            return None
        return value if math.isfinite(value) else None

    def get_percent(self) -> float | None:
        """Current master volume percent, or ``None`` if Windows can't say.

        Prefers PyCaw ``GetMasterVolumeLevelScalar`` (0..1).  Falls back to
        deriving percent from current dB across ``[vol_min, vol_max]``.
        """
        try:
            scalar = float(self.endpoint.GetMasterVolumeLevelScalar())
            if math.isfinite(scalar):
                return clamp(scalar * 100.0, 0.0, 100.0)
        except Exception:
            pass
        level_db = self.get_level_db()
        if level_db is None:
            return None
        span = self.vol_max - self.vol_min
        if span <= 0:
            return None
        return clamp((level_db - self.vol_min) / span * 100.0, 0.0, 100.0)


def build_volume_control() -> MasterVolume:
    """Create a :class:`MasterVolume` for the default Windows speakers.

    Lazily imports ``comtypes`` + ``pycaw`` only on Windows.  Raises
    :class:`GestureVolumeError` with an actionable message when Windows,
    PyCaw/comtypes, COM audio, an output device, or a valid volume range is
    unavailable.  Never reads or changes volume until asked to do so; reading
    ``GetVolumeRange`` only learns device limits.
    """
    check_windows()

    try:
        from comtypes import CLSCTX_ALL  # type: ignore[import-not-found]
    except Exception as exc:  # ImportError, OSError, comtypes internals
        raise GestureVolumeError(
            "Could not load `comtypes`, required by PyCaw on Windows. "
            "`pip install comtypes pycaw`, verify 64/32-bit Python matches, "
            f"and retry. Original error: {exc}"
        ) from exc

    try:
        from pycaw.pycaw import (  # type: ignore[import-not-found]
            AudioUtilities,
            IAudioEndpointVolume,
        )
    except Exception as exc:
        raise GestureVolumeError(
            "Could not import `pycaw.pycaw` (`AudioUtilities`, "
            "`IAudioEndpointVolume`). " + PYCAW_INSTALL_HINT + f" ({exc})"
        ) from exc

    from ctypes import POINTER, cast  # stdlib; safe everywhere

    try:
        devices = AudioUtilities.GetSpeakers()
        if devices is None:
            raise RuntimeError("AudioUtilities.GetSpeakers() returned None")
        interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        endpoint = cast(interface, POINTER(IAudioEndpointVolume))
    except Exception as exc:
        raise GestureVolumeError(
            "Could not activate the Windows master-volume endpoint "
            "(IAudioEndpointVolume). Check that Windows audio service is "
            "running, a speaker / output device is connected and enabled, "
            "and no policy blocks COM audio. " + PYCAW_INSTALL_HINT +
            f" Original error: {exc}"
        ) from exc

    try:
        raw_range = endpoint.GetVolumeRange()
        vol_min = float(raw_range[0])
        vol_max = float(raw_range[1])
    except Exception as exc:
        raise GestureVolumeError(
            "Could not read the speaker volume range "
            "(`GetVolumeRange()[:2]`, dB min/max). Check output device "
            f"health in Windows Sound settings. Original error: {exc}"
        ) from exc

    if not (math.isfinite(vol_min) and math.isfinite(vol_max)) or vol_min >= vol_max:
        raise GestureVolumeError(
            "Windows reported an invalid speaker volume range: "
            f"vol_min={vol_min!r}, vol_max={vol_max!r}; need finite "
            "vol_min < vol_max. Check output device in Windows Sound settings."
        )

    return MasterVolume(endpoint=endpoint, vol_min=vol_min, vol_max=vol_max)
