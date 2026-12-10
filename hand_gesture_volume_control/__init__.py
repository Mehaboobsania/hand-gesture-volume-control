"""Cleaned-up, testable version of Mizbanausheen/hand-gesture-volume-control.

Original upstream:
    https://github.com/Mizbanausheen/hand-gesture-volume-control

Core mapping/smoothing helpers are platform independent.  Camera, MediaPipe,
OpenCV, and Windows PyCaw volume access are loaded lazily; importing this
package does not require webcam, microphone, speaker, Windows-only packages,
or audio hardware.  Real master-volume control is Windows-only.

No claims are made here about verification on real webcam or audio hardware.
"""

from .audio import GestureVolumeError, MasterVolume
from .app import SessionConfig, run_session
from .cli import main
from .core import (
    MAX_DISTANCE,
    MIN_DISTANCE,
    apply_smoothing,
    clamp,
    distance_to_volume,
)

__version__ = "1.0.0"

__all__ = [
    "GestureVolumeError",
    "MAX_DISTANCE",
    "MIN_DISTANCE",
    "MasterVolume",
    "SessionConfig",
    "__version__",
    "apply_smoothing",
    "clamp",
    "distance_to_volume",
    "main",
    "run_session",
]
