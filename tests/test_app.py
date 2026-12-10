from __future__ import annotations

import builtins
import math
import sys
from types import SimpleNamespace
from typing import Any

import pytest

import hand_gesture_volume_control.app as app
from hand_gesture_volume_control.app import (
    SessionConfig,
    check_mediapipe_solutions_api,
    create_hands,
    open_camera,
    render_overlay,
    run_session,
    safe_window_setup,
    thumb_index_pixels,
)
from hand_gesture_volume_control.audio import GestureVolumeError
from hand_gesture_volume_control.core import distance_to_volume


# ------------------------------- fakes ------------------------------------

class FakeImage:
    def __init__(self, width=640, height=480) -> None:
        self.shape = (height, width, 3)


class FakeCap:
    def __init__(self, reads: list[Any] | None = None) -> None:
        self.reads = list(reads or [])
        self.released = False
        self.release_calls = 0
        self.read_calls = 0

    def read(self):
        self.read_calls += 1
        if not self.reads:
            return (False, None)
        item = self.reads.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item

    def release(self) -> None:
        self.released = True
        self.release_calls += 1


class FakeHands:
    def __init__(self, results: Any | None = None) -> None:
        self.results = results or SimpleNamespace(multi_hand_landmarks=[])
        self.closed = False
        self.close_calls = 0
        self.process_calls: list[Any] = []
        self.raise_on_process: Exception | None = None

    def process(self, img_rgb):
        self.process_calls.append(img_rgb)
        if self.raise_on_process is not None:
            raise self.raise_on_process
        return self.results

    def close(self) -> None:
        self.closed = True
        self.close_calls += 1


class FakeVolume:
    def __init__(self, vol_min=-65.25, vol_max=0.0) -> None:
        self.vol_min = vol_min
        self.vol_max = vol_max
        self.set_calls: list[float] = []
        self.level_db = (vol_min + vol_max) / 2
        self.percent = 50.0

    def set_level_db(self, level_db: float) -> float:
        # Fake records requested levels; run_session itself clamps.  It does
        # not touch real audio or OS volume.
        level = float(level_db)
        self.set_calls.append(level)
        self.level_db = level
        self.percent = max(0.0, min(100.0, level))
        return level

    def get_percent(self) -> float:
        return self.percent

    def get_level_db(self) -> float:
        return self.level_db


class FakeCV2:
    COLOR_BGR2RGB = 1
    FILLED = -1
    WINDOW_NORMAL = 0
    FONT_HERSHEY_SIMPLEX = 0
    LINE_AA = 1

    def __init__(self, keys: list[int] | None = None) -> None:
        self.keys = list(keys or [])
        self.flip_calls: list[int] = []
        self.cvt_color_calls = 0
        self.circle_calls: list[Any] = []
        self.line_calls: list[Any] = []
        self.put_text_calls: list[str] = []
        self.imshow_calls: list[Any] = []
        self.wait_key_calls = 0
        self.named_windows: list[Any] = []
        self.resize_calls: list[Any] = []
        self.move_calls: list[Any] = []
        self.destroyed = False
        self.destroy_calls = 0

    def flip(self, img, code):
        self.flip_calls.append(code)
        return img

    def cvtColor(self, img, code):  # noqa: N802 - OpenCV API
        self.cvt_color_calls += 1
        return img

    def circle(self, img, point, radius, color, thickness):  # noqa: N802
        self.circle_calls.append((point, radius, color, thickness))

    def line(self, img, point1, point2, color, thickness):  # noqa: N802
        self.line_calls.append((point1, point2, color, thickness))

    def putText(self, img, text, org, font, scale, color, thickness, line_type):  # noqa: N802
        self.put_text_calls.append(text)

    def imshow(self, window_name, img):  # noqa: N802
        self.imshow_calls.append((window_name, img))

    def waitKey(self, delay):  # noqa: N802
        self.wait_key_calls += 1
        if self.keys:
            return self.keys.pop(0)
        return -1

    def namedWindow(self, name, flags):  # noqa: N802
        self.named_windows.append((name, flags))

    def resizeWindow(self, name, width, height):  # noqa: N802
        self.resize_calls.append((name, width, height))

    def moveWindow(self, name, x, y):  # noqa: N802
        self.move_calls.append((name, x, y))

    def destroyAllWindows(self):  # noqa: N802
        self.destroyed = True
        self.destroy_calls += 1


def run_with_fakes(
    *,
    cap: FakeCap,
    hands: FakeHands | None = None,
    volume: FakeVolume | None = None,
    cv2: FakeCV2 | None = None,
    config: SessionConfig | None = None,
    mp_module: Any | None = None,
    volume_range: tuple[float, float] = (-65.25, 0.0),
):
    hands = hands or FakeHands()
    volume = volume or FakeVolume(*volume_range)
    cv2 = cv2 or FakeCV2()
    run_session(
        config or SessionConfig(),
        cv2_module=cv2,
        cap=cap,
        hands=hands,
        volume_controller=volume,
        volume_range=volume_range,
        mp_module=mp_module,
    )
    return hands, volume, cv2


# --------------------------- pure hand math -------------------------------

def test_thumb_index_pixels_original_landmarks_4_and_8():
    landmarks = [SimpleNamespace(x=0.0, y=0.0) for _ in range(21)]
    landmarks[4].x = 0.0
    landmarks[4].y = 0.0
    landmarks[8].x = 100 / 640
    landmarks[8].y = 0.0
    point1, point2, distance = thumb_index_pixels(landmarks, width=640, height=480)
    assert point1 == (0, 0)
    assert point2 == (100, 0)
    assert distance == pytest.approx(100.0)


def test_thumb_index_pixels_invalid():
    with pytest.raises(ValueError):
        thumb_index_pixels([], 640, 480)
    with pytest.raises(ValueError):
        thumb_index_pixels([SimpleNamespace(x=0, y=0)] * 8, 640, 480)
    with pytest.raises(ValueError):
        thumb_index_pixels([SimpleNamespace(x=0, y=0)] * 21, 0, 480)


# --------------------------- config validation ----------------------------

def test_session_config_defaults_and_validation():
    cfg = SessionConfig().validated()
    assert cfg.camera == 0
    assert cfg.min_distance == 30.0
    assert cfg.max_distance == 250.0
    assert cfg.smoothing == 0.0
    assert cfg.mirror is True
    assert cfg.preview is True


@pytest.mark.parametrize(
    "kwargs",
    [
        {"camera": -1},
        {"camera": 1.5},
        {"camera": True},
        {"camera": "0"},
        {"min_distance": -1},
        {"min_distance": 250, "max_distance": 30},
        {"min_distance": 30, "max_distance": 30},
        {"min_distance": math.nan},
        {"max_distance": math.inf},
        {"smoothing": -0.1},
        {"smoothing": 1.1},
        {"smoothing": math.nan},
    ],
)
def test_session_config_invalid_ranges(kwargs):
    with pytest.raises(GestureVolumeError):
        SessionConfig(**kwargs).validated()


def test_session_config_custom_values():
    cfg = SessionConfig(
        camera=2,
        min_distance=40,
        max_distance=240,
        smoothing=0.25,
        mirror=False,
        preview=False,
    ).validated()
    assert cfg.camera == 2
    assert cfg.min_distance == 40
    assert cfg.max_distance == 240
    assert cfg.smoothing == 0.25
    assert cfg.mirror is False
    assert cfg.preview is False


# ------------------------------ no hands ----------------------------------

def test_no_hand_leaves_volume_unchanged_and_cleans_up():
    cap = FakeCap([
        (True, FakeImage()),
        (True, FakeImage()),
        (True, FakeImage()),
        (False, None),
    ])
    hands = FakeHands(SimpleNamespace(multi_hand_landmarks=[]))
    volume = FakeVolume()
    before = volume.level_db
    cv2 = FakeCV2()

    run_session(
        SessionConfig(preview=False),
        cv2_module=cv2,
        cap=cap,
        hands=hands,
        volume_controller=volume,
        volume_range=(volume.vol_min, volume.vol_max),
    )

    assert volume.set_calls == []
    assert volume.level_db == before
    assert cap.released is True
    assert cap.release_calls == 1
    assert hands.closed is True
    assert hands.close_calls == 1
    assert cv2.destroyed is True
    assert cv2.destroy_calls == 1


def test_no_hand_results_none_leaves_volume_unchanged():
    cap = FakeCap([(True, FakeImage()), (False, None)])
    hands = FakeHands(SimpleNamespace(multi_hand_landmarks=None))
    hands_results, volume, _ = run_with_fakes(cap=cap, hands=hands, config=SessionConfig(preview=False))
    assert hands_results.process_calls
    assert volume.set_calls == []


# ------------------------- frame read failure -----------------------------

def test_frame_read_false_is_graceful_and_cleans_up():
    cap = FakeCap([(False, None)])
    hands, volume, cv2 = run_with_fakes(cap=cap, config=SessionConfig(preview=False))
    assert cap.released
    assert hands.closed
    assert cv2.destroyed
    assert volume.set_calls == []


def test_frame_read_none_img_is_graceful():
    cap = FakeCap([(True, None)])
    hands, _, _ = run_with_fakes(cap=cap, config=SessionConfig(preview=False))
    assert cap.released
    assert hands.closed


def test_frame_read_exception_is_graceful_and_cleans_up():
    cap = FakeCap([RuntimeError("camera read failed")])
    hands, volume, cv2 = run_with_fakes(cap=cap, config=SessionConfig(preview=False))
    assert cap.released
    assert hands.closed
    assert cv2.destroyed
    assert volume.set_calls == []


def test_cleanup_runs_on_processing_error():
    cap = FakeCap([(True, FakeImage())])
    hands = FakeHands()
    hands.raise_on_process = RuntimeError("mediapipe exploded")
    volume = FakeVolume()
    cv2 = FakeCV2()
    with pytest.raises(GestureVolumeError):
        run_session(
            SessionConfig(preview=False),
            cv2_module=cv2,
            cap=cap,
            hands=hands,
            volume_controller=volume,
            volume_range=(-65, 0),
        )
    assert cap.released
    assert hands.closed
    assert cv2.destroyed


def test_cleanup_runs_on_invalid_config_with_injected_resources():
    cap = FakeCap()
    hands = FakeHands()
    cv2 = FakeCV2()
    with pytest.raises(GestureVolumeError):
        run_session(
            SessionConfig(min_distance=300, max_distance=30),
            cv2_module=cv2,
            cap=cap,
            hands=hands,
            volume_controller=FakeVolume(),
            volume_range=(-65, 0),
        )
    assert cap.released
    assert hands.closed
    assert cv2.destroyed


def test_cleanup_errors_do_not_skip_remaining_teardown_or_mask_root(capsys):
    class ProcessingCap(FakeCap):
        def read(self):
            return (True, FakeImage())

    cap = ProcessingCap()
    hands = FakeHands()
    hands.raise_on_process = RuntimeError("root processing failure")
    cv2 = FakeCV2()

    original_release = cap.release

    def release_fails():
        original_release()
        raise RuntimeError("release failed")

    cap.release = release_fails  # type: ignore[method-assign]

    original_close = hands.close

    def close_fails():
        original_close()
        raise RuntimeError("close failed")

    hands.close = close_fails  # type: ignore[method-assign]

    original_destroy = cv2.destroyAllWindows

    def destroy_fails():
        original_destroy()
        raise RuntimeError("destroy failed")

    cv2.destroyAllWindows = destroy_fails  # type: ignore[method-assign]

    with pytest.raises(GestureVolumeError, match="root processing failure"):
        run_session(
            SessionConfig(preview=False),
            cv2_module=cv2,
            cap=cap,
            hands=hands,
            volume_controller=FakeVolume(),
            volume_range=(-65, 0),
        )
    assert cap.released
    assert hands.closed
    assert cv2.destroyed
    err = capsys.readouterr().err
    assert "release failed" in err
    assert "close failed" in err
    assert "destroy failed" in err


def test_keyboard_interrupt_during_release_still_closes_hands_and_windows():
    class InterruptReleaseCap(FakeCap):
        def read(self):
            return (False, None)

        def release(self):
            raise KeyboardInterrupt

    cap = InterruptReleaseCap()
    hands = FakeHands()
    cv2 = FakeCV2()
    run_session(
        SessionConfig(preview=False),
        cv2_module=cv2,
        cap=cap,
        hands=hands,
        volume_controller=FakeVolume(),
        volume_range=(-65, 0),
    )
    assert hands.closed
    assert cv2.destroyed


# ---------------------------- keyboard quit -------------------------------

@pytest.mark.parametrize("key", [ord("q"), ord("Q"), 27, ord("q") | 0x100])
def test_q_and_esc_quit_with_cleanup(key):
    cap = FakeCap([(True, FakeImage()), (True, FakeImage())])
    hands = FakeHands()
    volume = FakeVolume()
    cv2 = FakeCV2(keys=[key])
    run_session(
        SessionConfig(preview=True),
        cv2_module=cv2,
        cap=cap,
        hands=hands,
        volume_controller=volume,
        volume_range=(-65, 0),
    )
    assert len(cv2.imshow_calls) >= 1
    assert cv2.destroyed
    assert cap.released
    assert hands.closed
    # At most first frame processed before quit; never reads webcam.
    assert cap.release_calls == 1


def test_q_key_expression_original_and_esc():
    assert ord("q") in app.QUIT_KEYS
    assert 27 in app.QUIT_KEYS
    assert ord("Q") in app.QUIT_KEYS


def test_keyboard_interrupt_cleans_up():
    class InterruptCap(FakeCap):
        def read(self):
            raise KeyboardInterrupt

    cap = InterruptCap()
    hands = FakeHands()
    volume = FakeVolume()
    cv2 = FakeCV2()
    run_session(
        SessionConfig(preview=False),
        cv2_module=cv2,
        cap=cap,
        hands=hands,
        volume_controller=volume,
        volume_range=(-65, 0),
    )
    assert cap.released
    assert hands.closed
    assert cv2.destroyed
    assert volume.set_calls == []


def test_keyboard_interrupt_during_process_cleans_up():
    cap = FakeCap([(True, FakeImage())])
    hands = FakeHands()
    hands.raise_on_process = KeyboardInterrupt()
    cv2 = FakeCV2()
    run_session(
        SessionConfig(preview=False),
        cv2_module=cv2,
        cap=cap,
        hands=hands,
        volume_controller=FakeVolume(),
        volume_range=(-65, 0),
    )
    assert cap.released
    assert hands.closed
    assert cv2.destroyed


# -------------------------- hand volume output ----------------------------

def make_hand(width=640, height=480, distance_px=100.0) -> SimpleNamespace:
    landmarks = [SimpleNamespace(x=0.0, y=0.0) for _ in range(21)]
    landmarks[4].x = 0.0
    landmarks[4].y = 0.0
    landmarks[8].x = distance_px / width
    landmarks[8].y = 0.0
    return SimpleNamespace(landmark=landmarks)


def test_hand_distance_maps_and_clamps_volume_with_original_preview_output():
    vol_min, vol_max = -65.25, 0.0
    cap = FakeCap([(True, FakeImage()), (False, None)])
    hands = FakeHands(SimpleNamespace(multi_hand_landmarks=[make_hand(distance_px=100.0)]))
    volume = FakeVolume(vol_min, vol_max)
    cv2 = FakeCV2()
    drawn: list[Any] = []

    def draw_landmarks(img, hand, connections):
        drawn.append((hand, connections))

    fake_mp = SimpleNamespace(
        solutions=SimpleNamespace(
            hands=SimpleNamespace(HAND_CONNECTIONS={"fake": [(4, 8)]}),
            drawing_utils=SimpleNamespace(draw_landmarks=draw_landmarks),
        )
    )

    run_session(
        SessionConfig(preview=True, smoothing=0.0, mirror=True),
        cv2_module=cv2,
        cap=cap,
        hands=hands,
        volume_controller=volume,
        volume_range=(vol_min, vol_max),
        mp_module=fake_mp,
    )

    expected = distance_to_volume(100.0, vol_min, vol_max, 30.0, 250.0)
    assert volume.set_calls == [pytest.approx(expected)]
    assert vol_min <= volume.set_calls[0] <= vol_max
    assert len(cv2.circle_calls) >= 2
    assert len(cv2.line_calls) >= 1
    assert drawn
    overlay = "\n".join(cv2.put_text_calls)
    assert "Volume:" in overlay
    assert "dB" in overlay
    assert "Distance:" in overlay
    assert "100.0 px" in overlay
    assert cv2.flip_calls == [1]
    assert cv2.named_windows
    assert cv2.imshow_calls
    # It quits because no next frame, not because preview was disabled.
    assert cv2.wait_key_calls >= 1


def test_short_and_wide_distances_clamp_to_volume_range():
    vol_min, vol_max = -65.25, 0.0
    for distance, expected in [(0.0, vol_min), (1000.0, vol_max)]:
        cap = FakeCap([(True, FakeImage()), (False, None)])
        hands = FakeHands(SimpleNamespace(multi_hand_landmarks=[make_hand(distance_px=distance)]))
        volume = FakeVolume(vol_min, vol_max)
        run_session(
            SessionConfig(preview=False, min_distance=30, max_distance=250),
            cv2_module=FakeCV2(),
            cap=cap,
            hands=hands,
            volume_controller=volume,
            volume_range=(vol_min, vol_max),
        )
        assert volume.set_calls[0] == pytest.approx(expected)


def test_optional_smoothing_applies_between_hand_frames():
    vol_min, vol_max = -60.0, 0.0
    first = make_hand(distance_px=30.0)
    second = make_hand(distance_px=250.0)
    cap = FakeCap([(True, FakeImage()), (True, FakeImage()), (False, None)])
    hands = FakeHands(SimpleNamespace(multi_hand_landmarks=[first]))
    # Change returned hand between reads.
    original_process = hands.process

    def process(img_rgb):
        result = original_process(img_rgb)
        if len(hands.process_calls) == 1:
            return SimpleNamespace(multi_hand_landmarks=[first])
        return SimpleNamespace(multi_hand_landmarks=[second])

    hands.process = process  # type: ignore[method-assign]
    volume = FakeVolume(vol_min, vol_max)
    run_session(
        SessionConfig(preview=False, smoothing=0.5),
        cv2_module=FakeCV2(),
        cap=cap,
        hands=hands,
        volume_controller=volume,
        volume_range=(vol_min, vol_max),
    )
    assert volume.set_calls[0] == pytest.approx(vol_min)
    assert volume.set_calls[1] == pytest.approx((vol_min + vol_max) / 2)
    assert volume.set_calls[1] != pytest.approx(vol_max)


# ------------------------- mirror + preview modes --------------------------

def test_mirror_flag_controls_flip():
    for mirror in (True, False):
        cap = FakeCap([(True, FakeImage()), (False, None)])
        _, _, cv2 = run_with_fakes(
            cap=cap,
            config=SessionConfig(preview=False, mirror=mirror),
        )
        assert cv2.flip_calls == ([1] if mirror else [])


def test_no_preview_disables_window_imshow_and_keyboard_but_still_processes():
    cap = FakeCap([(True, FakeImage()), (False, None)])
    hands = FakeHands()
    volume = FakeVolume()
    cv2 = FakeCV2(keys=[ord("q")])
    run_session(
        SessionConfig(preview=False),
        cv2_module=cv2,
        cap=cap,
        hands=hands,
        volume_controller=volume,
        volume_range=(-65, 0),
    )
    assert cv2.named_windows == []
    assert cv2.resize_calls == []
    assert cv2.move_calls == []
    assert cv2.imshow_calls == []
    assert cv2.wait_key_calls == 0
    assert hands.process_calls
    # Conversion still occurs; no hand in this test means volume unchanged.
    assert volume.set_calls == []
    assert cap.released and hands.closed and cv2.destroyed


def test_preview_renders_status_line_and_original_window_name():
    cap = FakeCap([(True, FakeImage()), (False, None)])
    cv2 = FakeCV2()
    run_session(
        SessionConfig(preview=True),
        cv2_module=cv2,
        cap=cap,
        hands=FakeHands(),
        volume_controller=FakeVolume(),
        volume_range=(-65, 0),
    )
    assert cv2.named_windows[0][0] == "Volume Control"
    assert cv2.resize_calls[0][1:] == (640, 480)
    assert cv2.imshow_calls[0][0] == "Volume Control"
    text = "\n".join(cv2.put_text_calls)
    assert "Volume:" in text and "dB" in text and "Distance:" in text
    assert "no hand" in text.lower() or "No hand" in text
    assert "volume unchanged" in text


def test_render_overlay_distance_percent_db_and_no_hand():
    cv2 = FakeCV2()
    img = FakeImage()
    render_overlay(cv2, img, percent=12.3, db=-45.6, distance=78.9, hand_detected=True)
    assert any("12.3%" in text for text in cv2.put_text_calls)
    assert any("-45.6 dB" in text for text in cv2.put_text_calls)
    assert any("78.9 px" in text for text in cv2.put_text_calls)

    cv2_no_hand = FakeCV2()
    render_overlay(cv2_no_hand, img, percent=12.3, db=-45.6, distance=None, hand_detected=False)
    text = "\n".join(cv2_no_hand.put_text_calls)
    assert "-- px" in text
    assert "No hand detected - volume unchanged" in text


# ------------------------------- windows ----------------------------------

def test_safe_window_setup_clamps_right_side_top_placement(monkeypatch):
    monkeypatch.setattr(app, "_screen_size", lambda: (2000, 1000))
    cv2 = FakeCV2()
    safe_window_setup(cv2, "Volume Control", 640, 480)
    name, x, y = cv2.move_calls[0]
    assert name == "Volume Control"
    assert x == 1340                  # 2000 - 640 - 20 original right margin
    assert y == 30
    assert x >= 0 and y >= 0
    assert x + 640 <= 2000
    assert y + 480 <= 1000


def test_safe_window_setup_clamps_small_screen(monkeypatch):
    monkeypatch.setattr(app, "_screen_size", lambda: (320, 240))
    cv2 = FakeCV2()
    safe_window_setup(cv2, preview_w=640, preview_h=480)
    _, x, y = cv2.move_calls[0]
    assert x == 0
    assert y == 0


def test_safe_window_setup_skips_move_without_screen_metrics(monkeypatch):
    monkeypatch.setattr(app, "_screen_size", lambda: None)
    cv2 = FakeCV2()
    safe_window_setup(cv2)
    assert cv2.move_calls == []
    assert cv2.named_windows


def test_safe_window_setup_placement_errors_are_nonfatal(monkeypatch):
    monkeypatch.setattr(app, "_screen_size", lambda: (2000, 1000))

    class BadWindow(FakeCV2):
        def namedWindow(self, name, flags):  # noqa: N802
            raise RuntimeError("no display")

    safe_window_setup(BadWindow())       # no raise

    class BadMove(FakeCV2):
        def moveWindow(self, name, x, y):  # noqa: N802
            raise RuntimeError("cannot move")

    safe_window_setup(BadMove())         # no raise


# ------------------------- optional dependencies --------------------------

def test_require_cv2_missing_friendly(monkeypatch):
    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "cv2":
            raise ImportError("No module named cv2")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    monkeypatch.delitem(sys.modules, "cv2", raising=False)
    with pytest.raises(GestureVolumeError) as exc_info:
        app.require_cv2()
    message = str(exc_info.value)
    assert "OpenCV" in message
    assert "pip install opencv-python" in message


def test_require_mediapipe_missing_friendly(monkeypatch):
    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "mediapipe":
            raise ImportError("No module named mediapipe")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    monkeypatch.delitem(sys.modules, "mediapipe", raising=False)
    with pytest.raises(GestureVolumeError) as exc_info:
        app.require_mediapipe()
    message = str(exc_info.value)
    assert "MediaPipe" in message
    assert "pip install mediapipe" in message
    assert "mp.solutions.hands" in message


def test_check_mediapipe_solutions_api_friendly_when_solutions_missing():
    with pytest.raises(GestureVolumeError, match="mp.solutions.hands"):
        check_mediapipe_solutions_api(SimpleNamespace(__version__="fake"))
    with pytest.raises(GestureVolumeError, match="mp.solutions.hands"):
        check_mediapipe_solutions_api(SimpleNamespace(solutions=SimpleNamespace()))
    with pytest.raises(GestureVolumeError, match="drawing_utils"):
        check_mediapipe_solutions_api(
            SimpleNamespace(
                solutions=SimpleNamespace(
                    hands=SimpleNamespace(Hands=object, HAND_CONNECTIONS=[]),
                    drawing_utils=SimpleNamespace(),
                )
            )
        )


def test_create_hands_uses_original_mediapipe_api_and_settings():
    constructed: list[dict[str, Any]] = []

    class FakeSolutionsHands:
        def __init__(self, **kwargs):
            constructed.append(kwargs)

        def close(self):
            pass

    fake_mp = SimpleNamespace(
        solutions=SimpleNamespace(
            hands=SimpleNamespace(Hands=FakeSolutionsHands, HAND_CONNECTIONS=[]),
            drawing_utils=SimpleNamespace(draw_landmarks=lambda *args: None),
        )
    )
    hands = create_hands(fake_mp)
    assert isinstance(hands, FakeSolutionsHands)
    assert constructed == [{"max_num_hands": 1, "min_detection_confidence": 0.7}]


def test_open_camera_success_and_failures():
    class GoodCV2:
        def __init__(self, cap): self.cap = cap
        def VideoCapture(self, index):  # noqa: N802
            self.index = index
            return self.cap

    cap = FakeCap()
    cap.released = False
    # FakeCap.isOpened missing; add dynamically.
    cap.isOpened = lambda: True  # type: ignore[attr-defined]
    opened = open_camera(GoodCV2(cap), 1)
    assert opened is cap

    class ClosedCap(FakeCap):
        def isOpened(self):  # noqa: N802
            return False

    closed = ClosedCap()
    class CV2Closed:
        def VideoCapture(self, index): return closed  # noqa: N802

    with pytest.raises(GestureVolumeError, match="webcam/camera"):
        open_camera(CV2Closed(), 0)
    assert closed.released

    class CV2Raises:
        def VideoCapture(self, index): raise OSError("no camera")  # noqa: N802

    with pytest.raises(GestureVolumeError, match="Could not open webcam"):
        open_camera(CV2Raises(), 0)

    with pytest.raises(GestureVolumeError):
        open_camera(GoodCV2(cap), -1)


def test_run_session_open_camera_failure_friendly_and_cleanup_hands(monkeypatch):
    # If open_camera fails after any partial setup, run_session finally still
    # releases passed resources and destroys windows.  Its own partial cap is
    # released inside open_camera.
    passed_cap = FakeCap()
    hands = FakeHands()
    cv2 = FakeCV2()
    monkeypatch.setattr(app, "open_camera", lambda cv2_module, index: (_ for _ in ()).throw(GestureVolumeError("no webcam")))
    # We inject hands/cv2 but let run_session call open_camera only if cap is
    # omitted; passed_cap would otherwise bypass it.  Test open_camera above
    # covers actual failure; here verify run_session cleanup on failure.
    with pytest.raises(GestureVolumeError, match="no webcam"):
        run_session(
            SessionConfig(preview=False),
            cv2_module=cv2,
            hands=hands,
            volume_controller=FakeVolume(),
            volume_range=(-65, 0),
        )
    assert hands.closed
    assert cv2.destroyed
    _ = passed_cap
