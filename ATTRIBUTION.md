# Source attribution and honesty

## Original project

This repository is a cleaned-up, testable refactor of the team repository:

- **Repository:** `Mizbanausheen/hand-gesture-volume-control`
- **URL:** https://github.com/Mizbanausheen/hand-gesture-volume-control
- **Original runtime:** Windows Python real-time webcam volume control
- **Original dependencies named by the source:** `opencv-python`, `mediapipe`,
  `numpy`, `comtypes`, `pycaw`
- **Original intent:** MediaPipe hand tracking; thumb + index finger distance;
  OpenCV preview; PyCaw master volume; NumPy interpolation; Comtypes
- **Original distance mapping:** `[30, 250]` pixels -> `[volMin, volMax]`
  speaker range, i.e. `numpy.interp(length, [30, 250], [volMin, volMax])`
- **Original hand landmarks:** thumb tip landmark `4`, index tip landmark `8`
- **Original preview output:** `Volume Control` window; magenta thumb/index
  circles; line between them; full MediaPipe hand landmarks; original size /
  safe top-right placement pattern preserved where possible
- **Original quit:** `q`; this version also accepts `ESC`, `Q`, Ctrl+C, and
  graceful frame-read failure / no-hand behavior
- **Original instructions:** preserved verbatim in `ORIGINAL_README.md` and
  repeated in `README.md` under "Original instructions preserved"

The original source readme contained no license file and no explicit license
grant inside `readme.md`. **No license is invented here.** Check with the
original authors before copying, redistributing, or reusing code commercially.

## What changed in this cleaned-up version

- Source package `hand_gesture_volume_control`; top-level `python main.py`;
  `python -m main`; `python -m hand_gesture_volume_control`.
- Pure testable helpers: `clamp`, `distance_to_volume`, `apply_smoothing`;
  original NumPy `[30, 250]` -> `[volMin, volMax]` mapping retained as the
  default while making ranges testable; `numpy` remains listed from original
  requirements even though interpolation no longer needs to call `np.interp`.
- Optional `smoothing`, `mirror`, `no-preview`, camera, min/max distance CLI
  args; mirror default on; no-preview default off; smoothing default off.
- Lazy / conditional imports for OpenCV, MediaPipe, PyCaw, comtypes, Windows
  APIs; friendly `GestureVolumeError`; no import-time webcam/audio/Windows
  crash.  Real master-volume output remains **Windows-only** through PyCaw
  `IAudioEndpointVolume.SetMasterVolumeLevel` clamped to `GetVolumeRange`
  `[volMin, volMax]`.  No microphone input is read.
- Robust `try/finally` cleanup: `cap.release`, `hands.close`,
  `cv2.destroyAllWindows`; no-hand frames leave volume unchanged; `q` / ESC
  quit; `KeyboardInterrupt`; frame read failure; safe window placement; volume
  clamp.  Preview displays volume percent + dB + distance.
- Requirements + pyproject + tests + docs; no secrets, webcam captures,
  audio recordings, generated caches, or other artifacts.

## Honest verification scope

Automated verification uses synthetic/fake inputs only: **no webcam, no
microphone, no speaker/audio endpoint reads that alter state, no real audio
hardware, no system-volume changes**, no upstream push, no GitHub changes, no
network changes, and no modification of the original source repository.

**Not verified on real Windows webcam + audio hardware.** No claims are made
that real-time latency, specific webcams, Windows audio devices, privacy
permissions, speaker behavior, microphone behavior, MediaPipe tracking
quality, or real volume output were tested.  What was checked in this
environment (where available) is static imports, compilation, pure unit tests,
CLI help, package `python -m`, and `python main.py` launching only as far as
friendly error / `--help` checks that do not need hardware.  See verification
report in README and the final task report.
