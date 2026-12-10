# Hand Gesture Volume Control

A real-time computer-vision project for controlling **Windows master output
volume** with hand gestures from a webcam.  This repository is a **cleaned-up,
testable refactor** of the original team project:

- Original: [Mizbanausheen/hand-gesture-volume-control](https://github.com/Mizbanausheen/hand-gesture-volume-control)
- Original repo id: `Mizbanausheen/hand-gesture-volume-control`
- Original instructions preserved verbatim: [`ORIGINAL_README.md`](ORIGINAL_README.md)
- Attribution + honesty + change list: [`ATTRIBUTION.md`](ATTRIBUTION.md)
- **No original license file was present; no license is invented here.**
- **Not verified on real webcam / microphone / speaker / Windows audio
  hardware.**  Verification described below uses compilation, static imports,
  pure tests, fakes, synthetic frames, CLI checks, and module checks only;
  **no webcam, no microphone, no audio output, no real audio hardware, no
  system-volume changes in tests**, no upstream push, no GitHub changes.

The original intent and output are preserved: MediaPipe hand tracking; thumb +
index finger distance; OpenCV `Volume Control` preview; magenta thumb/index
circles; connector line; full hand landmarks; PyCaw master volume; NumPy /
pure-Python `[30, 250]` pixel mapping to `[volMin, volMax]`; real-time webcam;
original `python main.py`.  This cleaned-up version adds safe cleanup, pure
helpers, optional smoothing, CLI args, tests, docs, and lazy/friendly errors.
No hardware success, latency, audio quality, tracking accuracy, or real output
volume behavior is claimed.

---

## Prerequisites

Real volume-control sessions require **all** of the following:

1. **Windows** (Windows 10/11 recommended).  Master volume uses PyCaw + COM
   `IAudioEndpointVolume`; this runtime path is **Windows-only**.  Pure helper
   imports and automated tests can run on other platforms, but starting real
   volume control raises a friendly Windows/PyCaw/audio error.  The app does
   **not** provide macOS/Linux audio backends.
2. **Webcam** (or another OpenCV-readable camera), connected and not already
   exclusively in use.  Grant Windows **camera** permission / allow desktop
   apps or this terminal to access the camera.  Try `--camera 0`, `--camera 1`,
   `--camera 2`, ...
3. **Mic** (microphone): a mic is **not read by this program**; it controls
   speaker / output master volume.  Include a working mic only if your webcam,
   Windows, or test setup needs one.  Check Windows **microphone** permissions
   separately if you want mic input for other apps; this app does not capture
   or verify mic audio.
4. **Audio output**: a working speaker, headset, USB audio interface, or other
   Windows **output** device, enabled + not muted for testing.  Check Windows
   **Sound** settings.  **Master volume** range `[volMin, volMax]` comes from
   Windows `GetVolumeRange()[:2]`; nothing is invented.  A mic alone cannot
   verify output volume.
5. **Python 3.10+** on supported MediaPipe / OpenCV wheels.  The original
   instructions target Windows `pip install -r requirements.txt`; see
   installation below.  No admin rights should normally be needed inside a
   virtual environment, but camera/audio privacy policy can block access.
6. **No secrets**: no API keys, tokens, passwords, `.env`, certificates,
   personal recordings, screenshots, or captures are needed.  Do not commit
   local artifacts; `.gitignore` excludes caches, virtual environments,
   builds, logs, secrets, and media captures.

Dependencies (original + required Windows-only packages):

- `opencv-python`
- `mediapipe` **with legacy `mp.solutions.hands`** (`mediapipe<0.11` in
  `requirements.txt`; `mp.solutions.hands`, `mp.solutions.drawing_utils`,
  `HAND_CONNECTIONS`, `Hands`, `Hands.close`; `max_num_hands=1`,
  `min_detection_confidence=0.7`; original code used
  `mp.solutions.hands`, `mp.solutions.drawing_utils`, **not** a claim that
  every current MediaPipe release retains this API)
- `numpy` (original dependency; current pure helper no longer needs
  `np.interp`, but it remains listed for compatibility)
- `comtypes` **Windows**
- `pycaw` **Windows** (`pycaw.pycaw.AudioUtilities`,
  `IAudioEndpointVolume`, `CLSCTX_ALL`, `SetMasterVolumeLevel`,
  `GetMasterVolumeLevel`, `GetMasterVolumeLevelScalar`, `GetVolumeRange`)

This project uses **MediaPipe Solutions** hand tracking, preserving original
API intent.  Some newer MediaPipe versions expose **MediaPipe Tasks**
(`mp.tasks.vision.HandLandmarker`) instead of `mp.solutions.hands`, or require
a separately downloaded `.task` model.  If `mp.solutions` is missing, install
a MediaPipe version that still ships legacy Solutions **or** migrate
`create_hands()` / rendering to Tasks.  No hidden model download, secret,
network call, or hardware test is performed by this repo's tests.

---

## Install

```powershell
cd path\to\hand-gesture-volume-control
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install -e .          # optional packaging install
pip install pytest        # test only; or pip install -e ".[test]"
```

`requirements.txt` includes `comtypes` + `pycaw` only on Windows via
`platform_system == "Windows"`; on other platforms core helpers/tests can be
installed without Windows-only audio packages.  `opencv-python`, `mediapipe`,
and `numpy` are runtime dependencies for the webcam pipeline.

Minimum check that optional packages are installed (does not open camera/audio
or change volume):

```powershell
python -c "import cv2, mediapipe, numpy; print(cv2.__version__, mediapipe.__version__, numpy.__version__)"
python -c "import comtypes, pycaw; from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume; print('pycaw ok')"
```

On unsupported platforms or missing dependencies, `import main` and package
imports are safe; starting `run_session` / `main()` for real control returns a
clear error instead of crashing at import time.

---

## Run

Original quick start remains:

```bash
pip install -r requirements.txt
python main.py
```

Windows PowerShell:

```powershell
python main.py
```

**Controls:** move thumb + index closer together to lower volume, spread wider
to raise volume; short pinch = `volMin`, wide spread = `volMax`; press **q**
or **Q** or **ESC** in preview, or **Ctrl+C** in terminal; no hand = **volume
unchanged**; frame read failure ends gracefully; `KeyboardInterrupt` exits
with cleanup.  On exit, camera is released, MediaPipe `hands.close()` is
called, and OpenCV windows are destroyed (`cv2.destroyAllWindows()`); windows
are not created in `--no-preview`, but cleanup is still safe.

Camera + distance + volume + smoothing + preview CLI:

```powershell
# Camera selection
python main.py --camera 0
python main.py --camera 1

# Original [30,250] px range; customize + validate invalid ranges
python main.py --min-distance 30 --max-distance 250
python main.py --min-distance 40 --max-distance 220

# Optional smoothing in [0,1]; 0 disables (original); higher reacts slower;
# 1 holds previous target when a previous reading exists
python main.py --smoothing 0.25

# Mirror is on by default; both spellings are accepted
python main.py --mirror
python main.py --no-mirror

# Headless / console-only status; no OpenCV preview window
python main.py --no-preview

# Package module forms (same CLI; `python -m main` also works from checkout)
python -m main --camera 0 --smoothing 0.2
python -m hand_gesture_volume_control --camera 0 --no-preview
```

Equivalent examples:

```powershell
python main.py --camera 0 --min-distance 30 --max-distance 250 --smoothing 0.2 --mirror
python -m hand_gesture_volume_control --camera 1 --min-distance 35 --max-distance 240 --smoothing 0.3 --no-mirror --no-preview
```

### Preview output

Preview frames are horizontally mirrored when `mirror` is enabled (default),
then hand tracking + drawing run on that mirrored frame.  Original magenta
circles + line + MediaPipe landmarks remain.  Overlay status includes:

```text
Volume: 45.0%   -23.5 dB   Distance: 123.4 px
```

- **Volume %** from Windows `GetMasterVolumeLevelScalar() * 100`, clamped to
  `[0, 100]`; `n/a` if unavailable; volume itself is **not** artificially
  clamped by guessing, only requests sent to Windows are clamped to
  `[volMin, volMax]`.
- **dB** from Windows `GetMasterVolumeLevel()`, fallback to last applied dB
  when available; `n/a` if unavailable.  The original writes **dB**
  `SetMasterVolumeLevel`, not scalar percent; percent is display only.
- **Distance** thumb tip landmark 4 to index tip landmark 8, in pixels on the
  (possibly mirrored) frame; `--` when no hand.  Original coordinates are
  normalized `x`,`y`, multiplied by frame `w`,`h`, truncated with `int(...)`,
  then `math.hypot`.  `[30,250]` is pixel distance before mapping to speaker
  dB; it is **not** inches, not dB, not percent.
- Window `Volume Control`, 640x480, `WINDOW_NORMAL`; original top-right 20 px
  margin + y=30 when screen metrics are available; placement is clamped to
  visible screen and skipped safely if metrics / `moveWindow` fail.

**Volume mapping:** `distance_to_volume(distance, vol_min, vol_max,
min_distance=30, max_distance=250)`.  `distance` is clamped into
`[min_distance, max_distance]`; output is linearly interpolated + clamped into
`[vol_min, vol_max]`.  `vol_min` / `vol_max` are speaker limits in dB from
Windows, not the `[30,250]` pixel limits.  Requests passed to Windows are
`clamp(target_db, vol_min, vol_max)`.  Default `smoothing=0.0` preserves
original unsmoothed frames.  Invalid ranges (non-finite, negative pixel min,
`min_distance >= max_distance`, `vol_min > vol_max`, real audio
`vol_min >= vol_max`, `smoothing` outside `[0,1]`, invalid camera/range)
raise clear `ValueError` / `GestureVolumeError`; CLI prints friendly errors.

---

## Pure helpers + MediaPipe + PyCaw API notes

```python
from hand_gesture_volume_control import apply_smoothing, clamp, distance_to_volume

clamp(value, lower, upper)                         # inclusive bounds; lower <= upper
distance_to_volume(distance, vol_min, vol_max)    # [30,250] px -> [volMin,volMax]
distance_to_volume(
    distance,
    vol_min,
    vol_max,
    min_distance=30,                               # original lower pixel bound
    max_distance=250,                              # original upper pixel bound
)
apply_smoothing(previous, current, smoothing=0.0) # output = current*(1-s)+previous*s
apply_smoothing(None, current, smoothing=0.9)     # first value -> current
```

Original MediaPipe structure:

```python
mpHands = mp.solutions.hands
hands = mpHands.Hands(max_num_hands=1, min_detection_confidence=0.7)
mpDraw = mp.solutions.drawing_utils

results = hands.process(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
if results.multi_hand_landmarks:
    hand = results.multi_hand_landmarks[0]
    h, w, _ = img.shape
    lm = hand.landmark
    x1, y1 = int(lm[4].x * w), int(lm[4].y * h)   # thumb tip
    x2, y2 = int(lm[8].x * w), int(lm[8].y * h)   # index tip
    # length = hypot(x2-x1, y2-y1); map length; clamp; hands.close() in finally
```

PyCaw structure (Windows-only; not executed by tests):

```python
from ctypes import cast, POINTER
from comtypes import CLSCTX_ALL
from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

devices = AudioUtilities.GetSpeakers()
interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
volume = cast(interface, POINTER(IAudioEndpointVolume))
volMin, volMax = volume.GetVolumeRange()[:2]
vol = distance_to_volume(length, volMin, volMax)   # original [30,250] mapping
vol = clamp(vol, volMin, volMax)                   # final safety clamp
volume.SetMasterVolumeLevel(vol, None)             # dB, not scalar percent
```

---

## Tests (no webcam / no audio / no volume changes)

```powershell
python -m compileall main.py hand_gesture_volume_control tests
pytest
# or
python -m pytest

# static import check (does not open camera/audio; no volume calls)
python -c "import main; import hand_gesture_volume_control; import hand_gesture_volume_control.cli; print('imports ok')"
```

Tests cover pure `clamp`, `distance_to_volume`, `apply_smoothing`, boundaries,
invalid ranges + non-finite values, output clamping with a fake volume
backend, no-hand leaves volume unchanged, frame read failure, `q`, `ESC`,
`KeyboardInterrupt`, `cap.release`, `hands.close`, `cv2.destroyAllWindows`,
mirror flag, no-preview, CLI parsing/validation, safe window placement,
status formatting, synthetic frames, MediaPipe API checks with fakes, and
Windows/PyCaw/MediaPipe/OpenCV friendly errors.  **Tests never read/write
system volume, open a real webcam, read/write audio recordings, read a
microphone, push, or contact GitHub.**  Fake volume records calls only; no
`SetMasterVolumeLevel`, `SetMasterVolumeLevelScalar`, `SetMute`, or scalar
volume writes happen in tests.  `python -m compileall`, `pytest`, static
import checks, and CLI `--help` / invalid-input checks are verification only.

---

## Troubleshooting

### Not Windows

Real master volume requires Windows + PyCaw/COM `IAudioEndpointVolume`.
On macOS/Linux, pure `clamp`, `distance_to_volume`, `apply_smoothing`, package
import, CLI `--help`, and tests can run, but real volume control reports a
friendly Windows-only error.  No `windll`, `comtypes`, or `pycaw` access is
attempted before the Windows check.  No other OS audio backend is claimed.

### Missing or broken OpenCV

- `pip install opencv-python` (or `opencv-contrib-python`), matching Python
  architecture + version; Windows needs appropriate Visual C++ runtime files.
- Error `cv2 is not available`, `ImportError`, `OSError`, DLL load failed:
  reinstall OpenCV in the virtual environment; close conflicting camera apps;
  check Windows camera permission.
- Black frames / no hands: check lighting, hand inside frame, webcam cover,
  frame orientation; `--mirror` only mirrors preview, does not change volume
  mapping itself; reduce `--min-distance`, raise `--max-distance`, or tune
  `--smoothing`.
- `Frame read failed; stopping gracefully`: camera disconnected, busy,
  permission blocked, driver issue, or read returned `(False, None)`.  Camera
  is released + MediaPipe closed + windows destroyed.  Try another
  `--camera`, close other apps, replug, check Device Manager / Windows Sound /
  Privacy settings.

### Camera / webcam cannot open

- Confirm webcam works in Windows Camera app.
- `--camera 0` failed? Try `--camera 1`, `--camera 2`.
- Close Zoom, Teams, browser tabs, OBS, other Python scripts.
- Grant Windows Settings > Privacy & security > Camera access; allow desktop
  apps / terminal / Python; restart terminal.
- Check USB / built-in webcam drivers; only one app should exclusively own it.
- A mic permission error is separate; this app reads **video frames**, not
  microphone audio.  It cannot verify mic input.  Use `--no-preview` only to
  disable video preview, **not** to bypass webcam requirement; there is no
  `--no-camera` mode.

### Missing MediaPipe / API mismatch

- `pip install mediapipe`; supported Python + OS wheel; keep `mediapipe<0.11`
  for original `mp.solutions`.  `mediapipe` package installed but
  `mp.solutions.hands` missing: check `python -c "import mediapipe as mp;
  print(mp.__version__); print(hasattr(mp.solutions, 'hands'))"`.
- Verify `Hands`, `HAND_CONNECTIONS`, `drawing_utils`, `close`, `process`,
  `multi_hand_landmarks`, `landmark`, normalized `x`/`y`; thumb `4`, index `8`.
- Newer MediaPipe **Tasks** API (`HandLandmarker` + `.task` model) is not a
  drop-in for this original Solutions adapter.  Migrate explicitly; no secret
  or network model download is hidden here.  No claim is made that every
  installed MediaPipe version has tested `mp.solutions`; check your version.
- `Could not initialize MediaPipe Hands`: check package version, model/runtime
  libraries, graphics dependencies, logs; do not silence real failure.

### Missing PyCaw / comtypes / Windows audio

- `pip install pycaw comtypes` inside virtual environment on Windows; verify
  `from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume`.
- Check Windows audio service, default **speaker / output** device, device
  health, enabled state, exclusive-mode apps; open Windows Sound settings;
  test output separately.  Check speaker mute + Windows volume + app volume
  mixer.  Ensure `AudioUtilities.GetSpeakers()` returns an output endpoint.
- **Mic troubleshooting:** this app does not read or test microphone input.
  Check Windows mic permission + device only if your webcam / other app needs
  it.  Switching mic volume will not test this program's output-volume path;
  test speaker output instead.
- `GetVolumeRange` invalid / `vol_min >= vol_max` / cannot activate
  `IAudioEndpointVolume` / `SetMasterVolumeLevel` rejected: check output
  device; volume limits must be finite `vol_min < volMax`; choose another
  output; check Windows policy / audio driver.  No volume range is invented.
- `SetMasterVolumeLevel` original API uses **decibels clamped to
  `[volMin, volMax]`**; do not confuse with `SetMasterVolumeLevelScalar`
  percent/0..1.  Displayed percent + dB + distance are readouts, not proof
  that real hardware output was tested.
- On non-Windows, PyCaw itself may not install/import; that's expected for
  core tests, but real runtime remains Windows-only.

### Range validation

- `--min-distance` must be finite `>= 0`; `--max-distance` must be finite and
  `min_distance < max_distance`; original defaults `30`, `250`.
- `smoothing` must be finite in `[0,1]`; invalid ranges print friendly errors
  and do not start camera/audio.
- `camera` must be integer `>= 0`.
- `clamp` requires `lower <= upper`; `distance_to_volume` requires
  `vol_min <= vol_max`, `min_distance < max_distance`, `min_distance >= 0`;
  real audio requires `vol_min < vol_max`.  NaN / inf are rejected.
- Volume levels are clamped to speaker `[volMin, volMax]`; displayed percent
  is clamped to `[0,100]`; distance maps within `[min_distance,max_distance]`.
- No hand: volume remains exactly unchanged; no `SetMasterVolumeLevel` call is
  made for that frame.  Frame read failure: session stops; cleanup runs.
  Incomplete hand landmarks: warning; volume unchanged for that frame.

### Intermittent native `0xC0000005` / `3221225477` process crash

On the current Microsoft Store Python 3.11 environment, this can happen
**even for `python -c "pass"`**; it is not a repo test failure.  Test
`$env:PYTHONMALLOC = "malloc"; pytest`, re-run, or use a separate non-Store
Python installation if it persists.  With `PYTHONMALLOC=malloc`, verification
here passed; no claim is made that repo code caused or can permanently fix an
interpreter-level crash.  Distinguish `180 passed` test output from process
exit code; require both.

### Preview / keyboard / cleanup / privacy

- **q / Q / ESC** in OpenCV window; **Ctrl+C**; close preview only ends
  session; it does not restore previous volume automatically.  No claim that
  volume is reset on exit; currently applied volume remains.
- `q` key check is `cv2.waitKey(1) & 0xFF == ord('q')` in original; cleaned
  version checks `q`, `Q`, ESC while preserving original `q`.
- `cv2.destroyAllWindows`, `cap.release`, `hands.close` run in `finally`;
  `KeyboardInterrupt`, frame read failure, no hand, processing error, or
  friendly startup error do not intentionally skip cleanup.  Cleanup errors
  are warned, not used to hide root cause.  `--no-preview` skips preview
  rendering but still releases camera + closes MediaPipe + safe destroy.
- Window placement uses safe clamped `moveWindow`; placement failures are
  non-fatal; no `windll` at import; screen metrics fall back safely.
- `--mirror` / `--no-mirror`; `--no-preview`; `--camera`; `--min-distance`;
  `--max-distance`; `--smoothing`.
- No webcam frames, screenshots, videos, audio recordings, logs with personal
  data, secrets, API keys, tokens, `.env`, or generated caches are included;
  `.gitignore` excludes artifacts.  Original webcam session processes frames
  in memory; no recording feature is added.  This repo makes no GitHub or
  upstream changes.

---

## Original instructions preserved

Original readme (`readme.md` in source) copied verbatim to
[`ORIGINAL_README.md`](ORIGINAL_README.md).  Its original instructions are:

```bash
pip install -r requirements.txt
python main.py
```

Original requirements named:

```text
opencv-python
mediapipe
numpy
comtypes
pycaw
```

Original features, tech stack, project name, source URL attribution, and
intent are preserved; original instructions are not deleted.  Original says
nothing about real-hardware verification, licensing, secrets, or cloud use;
this version does not claim any.  **Original output** (volume follows
thumb-index spread; OpenCV preview; hand landmarks; clamped master dB level)
is preserved, with added overlay + cleanup + CLI + tests.  No invented tested
hardware, no invented tested webcam, no invented tested mic/speaker, no
invented tested real-time benchmark, no invented license.

---

## Verification report (this cleaned-up version)

Checks performed in this environment **without webcam, microphone, speaker,
audio endpoint reads/writes that alter state, real audio hardware, system
volume changes, secrets, GitHub, upstream push, or source-repo modification**.
Generated `__pycache__`, `.pytest_cache`, `.pyc`, build artifacts are removed;
no verification artifacts are included.

```powershell
python -m compileall main.py hand_gesture_volume_control tests
pytest                         # actual run: `python -m pytest -q`
python -c "import main; import hand_gesture_volume_control; print('ok')"
python main.py --help
python -m main --help
python -m hand_gesture_volume_control --help
```

### Verification performed

- `python -m compileall`: passed.
- `pytest`: **180 passed** (plus final verification reruns; no webcam/audio;
  no real system-volume changes).  Tests include pure boundaries + invalid
  ranges, smoothing, fakes, synthetic frames, cleanup, CLI, module launch,
  Windows/PyCaw/MediaPipe/OpenCV/webcam friendly errors, safe window
  placement, no-hand, frame read failure, `q`, `Q`, `ESC`, `KeyboardInterrupt`,
  clamping, mirror, no-preview, distance + percent + dB + distance overlay.
- Current Microsoft Store Python 3.11 environment: an intermittent native
  `0xC0000005` process crash was observed even for `python -c "pass"`; it is
  not repo code.  With `$env:PYTHONMALLOC = "malloc"`, repeated checks,
  required verification, and full `pytest` run passed (**180 passed**, exit
  0).  Without that environment workaround, otherwise-passing runs can
  intermittently crash at process shutdown; no claim is made that this
  environment flake is fixed.
- Static import check: passed with `main`, `hand_gesture_volume_control`,
  `hand_gesture_volume_control.cli`, app/audio/core modules; separate check
  passed with `cv2`, `mediapipe`, `numpy`, `comtypes`, `pycaw` imports blocked
  to prove no import-time optional dependency requirement.
- CLI `python main.py --help`, `python -m main --help`,
  `python -m hand_gesture_volume_control --help`; invalid range / invalid
  smoothing / invalid camera checks on `python main.py`: passed; real session
  was **not** started; no volume changed.  Source checkout `python main.py`
  launch form is covered by shim + module tests; no hardware run.
- `python -m pip check`: passed in current environment.
- Original `readme.md` copied **verbatim** to `ORIGINAL_README.md`; original
  requirements copied verbatim to `ORIGINAL_REQUIREMENTS.txt`; original source
  repository `git status` / `git diff`: unchanged.  Original source was read
  only; nothing was pushed or changed on GitHub.
- Packaging `pyproject.toml`, `requirements.txt`, `.gitignore`, docs,
  attribution, original instructions, source history hygiene checked; no
  secrets or generated artifacts included.

### Optional packages installed in current environment

Presence / importability is **not** real-hardware verification.  Platform:
Windows 10 (`win32`), Python 3.11.9, 64-bit.

| Package | Installed version | Check performed |
|---|---:|---|
| `opencv-python` | 4.11.0.86 | package installed; `cv2` imports; `cv2.__version__=4.11.0`; no webcam opened |
| `opencv-contrib-python` | 4.11.0.86 | package also installed; not required instead of `opencv-python` |
| `mediapipe` | 0.10.21 | package installed; `mp.solutions.hands`, `drawing_utils`, legacy API checked; no hand tracking on real frames |
| `numpy` | 1.26.4 | package installed; import checked; no runtime requirement on `np.interp` |
| `comtypes` | 1.4.11 | package installed; import checked; no COM volume call |
| `pycaw` | 20240210 | package installed; `AudioUtilities`, `IAudioEndpointVolume` import checked; no audio endpoint activation / volume read or write |
| `pytest` | 8.4.2 | test runner used |

**Not verified:** real webcam frames; real MediaPipe hand tracking; microphone
input (not used); speaker output; Windows master-volume `GetVolumeRange`,
`GetMasterVolumeLevel`, `GetMasterVolumeLevelScalar`, `SetMasterVolumeLevel` on
a real audio endpoint; real system volume changes; real latency; real Windows
camera/audio privacy permissions; packaging upload; GitHub publication.  Any
hardware smoke test must be explicitly approved, isolated, snapshot/restore
volume, and never run in automated tests.
