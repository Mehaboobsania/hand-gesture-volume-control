"""Hand gesture volume control entry point.

Run either::

    python main.py
    python -m main
    python -m hand_gesture_volume_control

On Windows with webcam, MediaPipe, OpenCV, PyCaw, comtypes, speaker output,
and camera permissions ready, the defaults preserve original behavior.  Press
``q`` or ESC in the preview, or Ctrl+C in the terminal, to quit.  No-hand
frames leave volume unchanged.  Missing dependencies/hardware produce a
friendly error instead of an import-time crash.

Source attribution:
    Original project by Mizbanausheen team:
    https://github.com/Mizbanausheen/hand-gesture-volume-control
    Cleaned-up refactor preserves original intent + output; see README.md,
    ORIGINAL_README.md, and ATTRIBUTION.md.  Not verified on real hardware.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Keep `python main.py` working from a source checkout without installation.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from hand_gesture_volume_control.cli import main


if __name__ == "__main__":
    raise SystemExit(main())
