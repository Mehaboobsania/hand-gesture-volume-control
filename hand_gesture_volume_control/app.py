"""Real-time webcam + hand-tracking loop for Windows master-volume control.

The original project used module-level setup.  This version keeps startup,
processing, and cleanup in testable functions.  Optional dependencies
(OpenCV, MediaPipe, PyCaw/comtypes, Windows audio) are imported lazily inside
functions; importing this module is safe on unsupported platforms.

Original upstream project:
    https://github.com/Mizbanausheen/hand-gesture-volume-control
"""

from __future__ import annotations

import math
import sys
from dataclasses import dataclass
from math import hypot
from typing import Any

from .audio import GestureVolumeError, build_volume_control
from .core import (
    MAX_DISTANCE,
    MIN_DISTANCE,
    apply_smoothing,
    clamp,
    distance_to_volume,
    format_status_line,
    validate_distance_range,
    validate_smoothing,
)

WINDOW_NAME = "Volume Control"  # original window title
PREVIEW_WIDTH = 640  # original preview size
PREVIEW_HEIGHT = 480
ORIGINAL_SOURCE_URL = "https://github.com/Mizbanausheen/hand-gesture-volume-control"

# MediaPipe hand landmarks used by the original project.
THUMB_TIP = 4
INDEX_TIP = 8

QUIT_KEYS = (ord("q"), ord("Q"), 27)  # q / Q / ESC; original q retained.


@dataclass(frozen=True)
class SessionConfig:
    """CLI/runtime settings; defaults preserve the original behavior."""

    camera: int = 0
    min_distance: float = MIN_DISTANCE
    max_distance: float = MAX_DISTANCE
    smoothing: float = 0.0
    mirror: bool = True
    preview: bool = True
    window_name: str = WINDOW_NAME

    def validated(self) -> "SessionConfig":
        """Return self after checking ranges; raise GestureVolumeError."""
        if isinstance(self.camera, bool) or not isinstance(self.camera, int):
            raise GestureVolumeError(f"camera must be an integer, got {self.camera!r}")
        if self.camera < 0:
            raise GestureVolumeError(f"camera must be >= 0, got {self.camera}")
        try:
            validate_distance_range(self.min_distance, self.max_distance)
        except ValueError as exc:
            raise GestureVolumeError(str(exc)) from exc
        try:
            validate_smoothing(self.smoothing)
        except ValueError as exc:
            raise GestureVolumeError(str(exc)) from exc
        if not isinstance(self.mirror, bool):
            raise GestureVolumeError(f"mirror must be a boolean, got {self.mirror!r}")
        if not isinstance(self.preview, bool):
            raise GestureVolumeError(f"preview must be a boolean, got {self.preview!r}")
        if not self.window_name or not isinstance(self.window_name, str):
            raise GestureVolumeError("window_name must be a non-empty string")
        return self


def require_cv2() -> Any:
    """Return OpenCV, or raise a friendly install error. Lazy import."""
    try:
        import cv2  # type: ignore[import-not-found]
    except Exception as exc:  # ImportError, OSError (DLL), etc.
        raise GestureVolumeError(
            "OpenCV is required for webcam + preview. Install it with "
            "`pip install opencv-python` (or `opencv-contrib-python`); on "
            "Windows, check that the wheel matches your Python architecture "
            "and that Visual C++ runtime files are present. "
            f"Original error: {exc}"
        ) from exc
    return cv2


def require_mediapipe() -> Any:
    """Return MediaPipe, or raise a friendly install/API error. Lazy import."""
    try:
        import mediapipe as mp  # type: ignore[import-not-found]
    except Exception as exc:
        raise GestureVolumeError(
            "MediaPipe is required for hand tracking. Install it with "
            "`pip install mediapipe`, choose a release that still provides "
            "the legacy `mp.solutions.hands` API (this project preserves the "
            "original MediaPipe Solutions API, not only MediaPipe Tasks), "
            f"and verify your Python version is supported. Original error: {exc}"
        ) from exc
    return mp


def check_mediapipe_solutions_api(mp_module: Any) -> None:
    """Fail clearly when an installed MediaPipe lacks legacy Solutions."""
    solutions = getattr(mp_module, "solutions", None)
    hands_module = getattr(solutions, "hands", None) if solutions is not None else None
    if hands_module is None or not hasattr(hands_module, "Hands"):
        version = getattr(mp_module, "__version__", "unknown")
        raise GestureVolumeError(
            "Installed MediaPipe does not expose `mp.solutions.hands.Hands` "
            f"(version={version}). This project uses the original legacy "
            "MediaPipe Solutions hand-tracking API. Install a MediaPipe "
            "version that provides `mp.solutions`, or migrate this adapter "
            "to MediaPipe Tasks `HandLandmarker`. See README troubleshooting."
        )
    drawing_utils = getattr(solutions, "drawing_utils", None)
    if drawing_utils is None or not hasattr(drawing_utils, "draw_landmarks"):
        raise GestureVolumeError(
            "Installed MediaPipe does not expose "
            "`mp.solutions.drawing_utils.draw_landmarks`. Use a MediaPipe "
            "version with legacy Solutions drawing utilities."
        )


def create_hands(mp_module: Any | None = None) -> Any:
    """Create original-style MediaPipe Hands tracker; caller closes it."""
    mp = mp_module or require_mediapipe()
    check_mediapipe_solutions_api(mp)
    try:
        hands = mp.solutions.hands.Hands(
            max_num_hands=1,
            min_detection_confidence=0.7,
        )
    except Exception as exc:
        raise GestureVolumeError(
            "Could not initialize MediaPipe Hands. Check your MediaPipe "
            "version, model assets, graphics/runtime libraries, and that "
            "`mp.solutions.hands` is available. Original error: " + str(exc)
        ) from exc
    return hands


def open_camera(cv2_module: Any, camera_index: int) -> Any:
    """Open webcam/camera *camera_index*; friendly error + release on failure."""
    if isinstance(camera_index, bool) or not isinstance(camera_index, int):
        raise GestureVolumeError(
            f"camera must be an integer index, got {camera_index!r}"
        )
    if camera_index < 0:
        raise GestureVolumeError(f"camera must be >= 0, got {camera_index}")

    cap = None
    try:
        cap = cv2_module.VideoCapture(camera_index)
    except Exception as exc:
        raise GestureVolumeError(
            _webcam_error_message(camera_index, exc)
        ) from exc

    if cap is None:
        raise GestureVolumeError(_webcam_error_message(camera_index))

    try:
        opened = bool(cap.isOpened())
    except Exception as exc:
        _safe_release(cap)
        raise GestureVolumeError(_webcam_error_message(camera_index, exc)) from exc

    if not opened:
        _safe_release(cap)
        raise GestureVolumeError(_webcam_error_message(camera_index))
    return cap


def _webcam_error_message(camera_index: int, original_error: Exception | None = None) -> str:
    suffix = f" Original error: {original_error}" if original_error else ""
    return (
        f"Could not open webcam/camera index {camera_index}. Check that a "
        "webcam is connected, the camera is not already in use, Windows/"
        "privacy settings allow camera access for this app, and the camera "
        "index is correct (try `--camera 1`, `--camera 2`, ...). Close other "
        "camera apps and retry." + suffix
    )


def thumb_index_pixels(
    landmarks: Any,
    width: int,
    height: int,
    thumb_tip: int = THUMB_TIP,
    index_tip: int = INDEX_TIP,
) -> tuple[tuple[int, int], tuple[int, int], float]:
    """Return thumb point, index point, and pixel distance for one hand.

    Coordinates match the original: MediaPipe's normalized x/y values are
    multiplied by frame width/height and truncated with ``int(...)``; distance
    is ``math.hypot`` between those pixel points.
    """
    if width <= 0 or height <= 0:
        raise ValueError("frame width and height must be positive")
    if len(landmarks) <= max(thumb_tip, index_tip):
        raise ValueError(
            "MediaPipe hand landmarks are incomplete; expected at least "
            f"{max(thumb_tip, index_tip) + 1} landmarks"
        )
    thumb = landmarks[thumb_tip]
    index = landmarks[index_tip]
    x1, y1 = int(thumb.x * width), int(thumb.y * height)
    x2, y2 = int(index.x * width), int(index.y * height)
    distance = float(hypot(x2 - x1, y2 - y1))
    return (x1, y1), (x2, y2), distance


def _safe_call(obj: Any, method_name: str, *args: Any, warning: str) -> None:
    """Best-effort cleanup; cleanup errors must not mask session errors."""
    try:
        method = getattr(obj, method_name, None)
        if callable(method):
            method(*args)
    except KeyboardInterrupt as exc:
        # A second Ctrl+C during cleanup must not skip remaining teardown.
        print(f"Warning: {warning}: interrupted ({exc})", file=sys.stderr)
    except Exception as exc:
        print(f"Warning: {warning}: {exc}", file=sys.stderr)


def _safe_release(cap: Any) -> None:
    if cap is None:
        return
    _safe_call(cap, "release", warning="could not release webcam/camera")


def _safe_close_hands(hands: Any) -> None:
    if hands is None:
        return
    _safe_call(hands, "close", warning="could not close MediaPipe Hands")


def _safe_destroy_windows(cv2_module: Any) -> None:
    if cv2_module is None:
        return
    _safe_call(
        cv2_module,
        "destroyAllWindows",
        warning="could not destroy OpenCV windows",
    )


def _screen_size() -> tuple[int, int] | None:
    """Windows screen size in pixels, or None; never required for startup."""
    if sys.platform != "win32":
        return None
    try:
        from ctypes import windll  # Windows-only; lazy + guarded

        screen_w = int(windll.user32.GetSystemMetrics(0))
        screen_h = int(windll.user32.GetSystemMetrics(1))
    except Exception:
        return None
    if screen_w <= 0 or screen_h <= 0:
        return None
    return screen_w, screen_h


def safe_window_setup(
    cv2_module: Any,
    window_name: str = WINDOW_NAME,
    preview_w: int = PREVIEW_WIDTH,
    preview_h: int = PREVIEW_HEIGHT,
) -> None:
    """Create/resize/move preview safely; placement failures are non-fatal.

    Preserves original ``Volume Control`` window, 640x480 size, top-right
    placement with a 20 px margin, but clamps placement inside the screen and
    skips moving when screen metrics are unavailable.
    """
    try:
        window_normal = getattr(cv2_module, "WINDOW_NORMAL", 0)
        cv2_module.namedWindow(window_name, window_normal)
    except Exception as exc:
        print(f"Warning: could not create OpenCV window: {exc}", file=sys.stderr)
        return

    try:
        cv2_module.resizeWindow(window_name, int(preview_w), int(preview_h))
    except Exception as exc:
        print(f"Warning: could not resize OpenCV window: {exc}", file=sys.stderr)

    screen = _screen_size()
    if screen is None:
        return

    screen_w, screen_h = screen
    preview_w_i = max(1, int(preview_w))
    preview_h_i = max(1, int(preview_h))
    try:
        # Original: right side, 20 px margin, y=30; clamp into visible area.
        x = screen_w - preview_w_i - 20
        y = 30
        x = int(clamp(x, 0, max(0, screen_w - preview_w_i)))
        y = int(clamp(y, 0, max(0, screen_h - preview_h_i)))
        cv2_module.moveWindow(window_name, x, y)
    except Exception as exc:
        print(f"Warning: could not move OpenCV window: {exc}", file=sys.stderr)


def _draw_text(cv2_module: Any, img: Any, text: str, org: tuple[int, int], row_offset: int = 0) -> None:
    """Draw readable text; never let overlay rendering kill volume control."""
    try:
        font = getattr(cv2_module, "FONT_HERSHEY_SIMPLEX", 0)
        x, y = org
        # Shadow + foreground for contrast. Original drawing remains intact.
        cv2_module.putText(
            img, text, (x + 1, y + row_offset + 1), font, 0.55,
            (0, 0, 0), 2, getattr(cv2_module, "LINE_AA", 1),
        )
        cv2_module.putText(
            img, text, (x, y + row_offset), font, 0.55,
            (255, 255, 255), 1, getattr(cv2_module, "LINE_AA", 1),
        )
    except Exception as exc:
        print(f"Warning: could not draw overlay text: {exc}", file=sys.stderr)


def render_overlay(
    cv2_module: Any,
    img: Any,
    *,
    percent: float | None,
    db: float | None,
    distance: float | None,
    hand_detected: bool,
) -> str:
    """Draw volume percent + dB + distance; return the status line."""
    line = format_status_line(
        percent=percent,
        db=db,
        distance=distance,
        hand_detected=hand_detected,
    )
    _draw_text(cv2_module, img, line, (12, 30))
    if not hand_detected:
        _draw_text(cv2_module, img, "No hand detected - volume unchanged", (12, 54))
    _draw_text(cv2_module, img, "q / ESC quit", (12, 78))
    return line


def _safe_percent(volume_controller: Any) -> float | None:
    try:
        getter = getattr(volume_controller, "get_percent", None)
        if getter is None:
            return None
        value = getter()
        if value is None:
            return None
        value_f = float(value)
        return clamp(value_f, 0.0, 100.0) if math.isfinite(value_f) else None
    except Exception:
        return None


def _safe_level_db(volume_controller: Any, fallback: float | None = None) -> float | None:
    try:
        getter = getattr(volume_controller, "get_level_db", None)
        if getter is not None:
            value = getter()
            if value is not None:
                value_f = float(value)
                if math.isfinite(value_f):
                    return value_f
    except Exception:
        pass
    if fallback is None:
        return None
    return fallback if math.isfinite(fallback) else None


def _render_hand(
    cv2_module: Any,
    img: Any,
    hand: Any,
    point1: tuple[int, int],
    point2: tuple[int, int],
    mp_module: Any,
) -> None:
    """Original output: circles, connector line, full MediaPipe landmarks."""
    try:
        circle_color = (255, 0, 255)
        filled = getattr(cv2_module, "FILLED", -1)
        cv2_module.circle(img, point1, 15, circle_color, filled)
        cv2_module.circle(img, point2, 15, circle_color, filled)
        cv2_module.line(img, point1, point2, circle_color, 3)
    except Exception as exc:
        print(f"Warning: could not draw hand points: {exc}", file=sys.stderr)

    try:
        solutions = mp_module.solutions
        solutions.drawing_utils.draw_landmarks(
            img,
            hand,
            solutions.hands.HAND_CONNECTIONS,
        )
    except Exception as exc:
        # Hand tracking + volume must survive a drawing-only problem, but say so.
        print(f"Warning: could not draw MediaPipe landmarks: {exc}", file=sys.stderr)


def run_session(
    config: SessionConfig | None = None,
    *,
    cv2_module: Any | None = None,
    cap: Any | None = None,
    hands: Any | None = None,
    volume_controller: Any | None = None,
    volume_range: tuple[float, float] | None = None,
    mp_module: Any | None = None,
) -> None:
    """Run webcam volume control with guaranteed cleanup.

    Injected ``cap`` / ``hands`` / ``volume_controller`` / ``cv2_module`` are
    used by tests; no test needs a webcam, microphone, speaker, or real
    system-volume changes.  When *cap* is omitted, opens ``--camera`` index.
    When *hands* is omitted, creates original MediaPipe Hands.  When
    *volume_controller* is omitted, creates Windows PyCaw master volume.

    Original loop preserved: read frame -> RGB -> MediaPipe -> thumb/index
    pixels -> distance -> volume range map -> clamped ``SetMasterVolumeLevel``
    equivalent -> OpenCV preview.  No hand detected: volume is left unchanged.
    Optional *smoothing* blends successive target dB levels.  With *mirror*,
    preview and tracking use a horizontally flipped webcam frame.
    """
    cv2 = cv2_module
    cap_obj = cap
    hands_obj = hands
    volume_obj = volume_controller
    mp = mp_module

    try:
        cfg = (config or SessionConfig()).validated()
        if cv2 is None:
            cv2 = require_cv2()

        if volume_obj is None:
            volume_obj = build_volume_control()
        if volume_range is not None:
            vol_min, vol_max = volume_range
        else:
            vol_min = float(getattr(volume_obj, "vol_min"))
            vol_max = float(getattr(volume_obj, "vol_max"))

        try:
            vol_min_f = float(vol_min)
            vol_max_f = float(vol_max)
        except (TypeError, ValueError, OverflowError) as exc:
            raise GestureVolumeError(
                f"Invalid volume range from audio backend: {vol_min!r}, {vol_max!r}"
            ) from exc
        if not (math.isfinite(vol_min_f) and math.isfinite(vol_max_f)):
            raise GestureVolumeError(
                f"Invalid non-finite volume range: {vol_min!r}, {vol_max!r}"
            )
        if vol_min_f >= vol_max_f:
            raise GestureVolumeError(
                "Invalid volume range: need vol_min < vol_max, got "
                f"{vol_min_f}, {vol_max_f}"
            )

        if cap_obj is None:
            cap_obj = open_camera(cv2, cfg.camera)

        if hands_obj is None:
            if mp is None:
                mp = require_mediapipe()
            hands_obj = create_hands(mp)

        if cfg.preview:
            safe_window_setup(cv2, cfg.window_name, PREVIEW_WIDTH, PREVIEW_HEIGHT)

        smoothed_target_db: float | None = None

        while True:
            try:
                success, img = cap_obj.read()
            except KeyboardInterrupt:
                raise
            except Exception as exc:
                print(
                    f"Frame read failed; stopping gracefully. ({exc})",
                    file=sys.stderr,
                )
                break

            if not success or img is None:
                print("Frame read failed; stopping gracefully.", file=sys.stderr)
                break

            if cfg.mirror:
                try:
                    img = cv2.flip(img, 1)
                except Exception as exc:
                    print(f"Warning: could not mirror frame: {exc}", file=sys.stderr)

            try:
                height, width = img.shape[:2]
                img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
                results = hands_obj.process(img_rgb)
            except KeyboardInterrupt:
                raise
            except Exception as exc:
                raise GestureVolumeError(
                    "Could not process a webcam frame with OpenCV/MediaPipe. "
                    f"Check camera frames, MediaPipe version, and runtime. ({exc})"
                ) from exc

            multi_hand_landmarks = getattr(results, "multi_hand_landmarks", None) or []
            hand_detected = bool(multi_hand_landmarks)
            distance: float | None = None
            applied_db: float | None = None

            if hand_detected:
                hand = multi_hand_landmarks[0]
                landmarks = getattr(hand, "landmark", hand)
                try:
                    point1, point2, distance = thumb_index_pixels(landmarks, width, height)
                except (TypeError, ValueError, OverflowError) as exc:
                    print(f"Warning: incomplete hand landmarks; volume unchanged. ({exc})", file=sys.stderr)
                    hand_detected = False
                else:
                    raw_target_db = distance_to_volume(
                        distance,
                        vol_min_f,
                        vol_max_f,
                        cfg.min_distance,
                        cfg.max_distance,
                    )
                    smoothed_target_db = apply_smoothing(
                        smoothed_target_db,
                        raw_target_db,
                        cfg.smoothing,
                    )
                    # Final clamp protects audio + display even if smoothing or
                    # backend math drifts.  Original output is master dB level.
                    target_db = clamp(smoothed_target_db, vol_min_f, vol_max_f)
                    smoothed_target_db = target_db

                    set_level = getattr(volume_obj, "set_level_db", None)
                    if callable(set_level):
                        # Original PyCaw SetMasterVolumeLevel returns None;
                        # MasterVolume returns applied dB, but neither return
                        # value is required for volume output or display.
                        set_level(target_db)
                        applied_db = target_db
                    else:
                        # Compatibility with raw PyCaw IAudioEndpointVolume.
                        endpoint = getattr(volume_obj, "endpoint", volume_obj)
                        clamped = clamp(target_db, vol_min_f, vol_max_f)
                        endpoint.SetMasterVolumeLevel(clamped, None)
                        applied_db = clamped

                    if cfg.preview:
                        if mp is None:
                            mp = require_mediapipe()
                        _render_hand(cv2, img, hand, point1, point2, mp)

            percent = _safe_percent(volume_obj)
            db = _safe_level_db(volume_obj, applied_db)
            status = render_overlay(
                cv2,
                img,
                percent=percent,
                db=db,
                distance=distance if hand_detected else None,
                hand_detected=hand_detected,
            ) if cfg.preview else format_status_line(
                percent=percent,
                db=db,
                distance=distance if hand_detected else None,
                hand_detected=hand_detected,
            )

            if cfg.preview:
                try:
                    cv2.imshow(cfg.window_name, img)
                except Exception as exc:
                    print(f"Warning: could not show preview: {exc}", file=sys.stderr)

                key = -1
                try:
                    key = cv2.waitKey(1)
                except Exception as exc:
                    print(f"Warning: could not read keyboard input: {exc}", file=sys.stderr)
                pressed = (key & 0xFF) if isinstance(key, int) else -1
                if pressed in QUIT_KEYS:
                    break
            else:
                print(status, flush=True)

    except KeyboardInterrupt:
        print("\nInterrupted; shutting down camera, MediaPipe, windows...", file=sys.stderr)
    finally:
        _safe_release(cap_obj)
        _safe_close_hands(hands_obj)
        _safe_destroy_windows(cv2)


def run_app(config: SessionConfig | None = None) -> None:
    """CLI-friendly real session wrapper."""
    run_session(config or SessionConfig())
