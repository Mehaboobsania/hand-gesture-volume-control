"""Pure, testable helpers for the hand-gesture volume control project.

This module has no third-party dependencies and never touches a webcam,
audio device, operating-system volume, or network.  Everything here can be
unit tested on any platform.

Original project (preserved intent):
    https://github.com/Mizbanausheen/hand-gesture-volume-control

The original mapping was ``numpy.interp(length, [30, 250], [volMin, volMax])``:
thumb-to-index pixel distance in ``[30, 250]`` mapped linearly onto the
speaker volume range ``[volMin, volMax]`` (decibels for PyCaw
``SetMasterVolumeLevel``), clamped at both ends.  ``MIN_DISTANCE`` /
``MAX_DISTANCE`` keep those original ``[30, 250]`` pixel bounds as defaults.
"""

from __future__ import annotations

import math

# Original hard-coded pixel distance bounds from the source project.
MIN_DISTANCE: float = 30.0
MAX_DISTANCE: float = 250.0

# Aliases using the original short names from the writeup.
MIN_DISTANCE_PX: float = MIN_DISTANCE
MAX_DISTANCE_PX: float = MAX_DISTANCE

__all__ = [
    "MAX_DISTANCE",
    "MAX_DISTANCE_PX",
    "MIN_DISTANCE",
    "MIN_DISTANCE_PX",
    "apply_smoothing",
    "clamp",
    "distance_to_volume",
    "format_status_line",
    "map_distance_to_volume",
    "smooth",
    "validate_distance_range",
    "validate_smoothing",
    "validate_volume_range",
]


def _finite_number(name: str, value: float) -> float:
    """Return *value* as a finite ``float`` or raise ``ValueError``."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a finite number, got {value!r}")
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{name} must be a finite number, got {value!r}") from exc
    if not math.isfinite(result):
        raise ValueError(f"{name} must be a finite number, got {value!r}")
    return result


def clamp(value: float, lower: float, upper: float) -> float:
    """Clamp *value* into the inclusive range ``[lower, upper]``.

    Boundaries are inclusive.  Values below *lower* return *lower*; values
    above *upper* return *upper*; values inside are returned unchanged.

    Raises:
        ValueError: if any argument is not a finite number, or if
            ``lower > upper``.  ``lower == upper`` is valid and returns that
            shared bound.
    """
    value_f = _finite_number("value", value)
    lower_f = _finite_number("lower", lower)
    upper_f = _finite_number("upper", upper)
    if lower_f > upper_f:
        raise ValueError(f"lower ({lower_f}) must not exceed upper ({upper_f})")
    if value_f < lower_f:
        return lower_f
    if value_f > upper_f:
        return upper_f
    return value_f


def validate_distance_range(min_distance: float, max_distance: float) -> None:
    """Validate pixel-distance bounds; require ``min_distance < max_distance``."""
    min_d = _finite_number("min_distance", min_distance)
    max_d = _finite_number("max_distance", max_distance)
    if min_d < 0:
        raise ValueError(f"min_distance must not be negative, got {min_d}")
    if min_d >= max_d:
        raise ValueError(
            f"min_distance ({min_d}) must be less than max_distance ({max_d})"
        )


def validate_volume_range(vol_min: float, vol_max: float) -> None:
    """Validate an output volume range; require ``vol_min < vol_max``.

    ``vol_min`` / ``vol_max`` are the speaker's own limits (for PyCaw,
    decibels from ``GetVolumeRange()[:2]``).  They are *not* invented.
    """
    low = _finite_number("vol_min", vol_min)
    high = _finite_number("vol_max", vol_max)
    if low > high:
        raise ValueError(f"vol_min ({low}) must not exceed vol_max ({high})")
    if low == high:
        raise ValueError(f"vol_min and vol_max must differ, both are {low}")


def validate_smoothing(smoothing: float) -> None:
    """Validate optional smoothing strength in the inclusive range ``[0, 1]``."""
    value = _finite_number("smoothing", smoothing)
    if value < 0.0 or value > 1.0:
        raise ValueError(f"smoothing must be between 0 and 1, got {value}")


def distance_to_volume(
    distance: float,
    vol_min: float,
    vol_max: float,
    min_distance: float = MIN_DISTANCE,
    max_distance: float = MAX_DISTANCE,
) -> float:
    """Map thumb-to-index pixel *distance* to a volume level.

    This replaces ``numpy.interp(distance, [30, 250], [volMin, volMax])``.

    * ``distance`` is clamped into ``[min_distance, max_distance]`` first, so
      short pinches map to ``vol_min`` and wide spreads map to ``vol_max``.
      The default input range is the original ``[30, 250]`` pixels.
    * Output is linearly interpolated between ``vol_min`` and ``vol_max`` and
      clamped into that range as a final safety net.
    * ``vol_min`` / ``vol_max`` are the destination range (PyCaw decibel
      limits for the original app); ``min_distance`` / ``max_distance`` are
      source pixel bounds.

    Raises:
        ValueError: if any number is not finite, if
            ``min_distance < 0``, if ``min_distance >= max_distance``, or if
            ``vol_min > vol_max``.
    """
    distance_f = _finite_number("distance", distance)
    vol_min_f = _finite_number("vol_min", vol_min)
    vol_max_f = _finite_number("vol_max", vol_max)
    min_d = _finite_number("min_distance", min_distance)
    max_d = _finite_number("max_distance", max_distance)

    if vol_min_f > vol_max_f:
        raise ValueError(f"vol_min ({vol_min_f}) must not exceed vol_max ({vol_max_f})")
    if min_d < 0:
        raise ValueError(f"min_distance must not be negative, got {min_d}")
    if min_d >= max_d:
        raise ValueError(
            f"min_distance ({min_d}) must be less than max_distance ({max_d})"
        )

    # Clamp input distance into the source range (numpy.interp clamps output;
    # clamping the input first is equivalent for a monotonic mapping).
    clamped_distance = clamp(distance_f, min_d, max_d)

    if vol_min_f == vol_max_f:
        return vol_min_f

    fraction = (clamped_distance - min_d) / (max_d - min_d)
    output = vol_min_f + fraction * (vol_max_f - vol_min_f)
    return clamp(output, vol_min_f, vol_max_f)


# Backwards-/forwards-friendly alias matching the writeup phrasing.
map_distance_to_volume = distance_to_volume


def apply_smoothing(
    previous: float | None,
    current: float,
    smoothing: float = 0.0,
) -> float:
    """Optional exponential smoothing toward *current*; returns a new value.

    ``smoothing`` is a strength in the inclusive range ``[0, 1]``:

    * ``0.0`` (default): smoothing disabled; returns *current* unchanged.
    * ``1.0``: maximum smoothing; returns *previous* (no movement) when a
      previous value exists.
    * values in between blend:
      ``output = current * (1 - smoothing) + previous * smoothing``.

    ``previous=None`` (e.g. first reading, or no earlier frame) returns
    *current*.  ``smoothing=0`` returns *current* even when *previous* is
    present.  The original project applies no smoothing; this helper exists so
    callers can opt in with ``--smoothing``.

    Raises:
        ValueError: if *current* / *smoothing* are not finite,
            ``smoothing`` is outside ``[0, 1]``, or *previous* is not
            ``None`` and not a finite number.
    """
    current_f = _finite_number("current", current)
    smoothing_f = _finite_number("smoothing", smoothing)
    if smoothing_f < 0.0 or smoothing_f > 1.0:
        raise ValueError(f"smoothing must be between 0 and 1, got {smoothing_f}")
    if previous is None:
        return current_f
    previous_f = _finite_number("previous", previous)
    return current_f * (1.0 - smoothing_f) + previous_f * smoothing_f


# Shorter alias.
smooth = apply_smoothing


def format_status_line(
    percent: float | None,
    db: float | None,
    distance: float | None,
    *,
    hand_detected: bool = True,
) -> str:
    """One-line readout: volume percent + dB + pixel distance.

    ``None`` values render as ``n/a`` / ``--`` (honest "unknown", never a
    fabricated number).  When *hand_detected* is false, distance renders as
    ``--`` and a ``no hand`` note is appended; volume is simply whatever the
    system currently reports, unchanged by this app.
    """
    percent_s = "n/a" if percent is None else f"{percent:.1f}"
    db_s = "n/a" if db is None else f"{db:.1f}"
    if hand_detected and distance is not None:
        distance_s = f"{distance:.1f}"
    else:
        distance_s = "--"
    line = f"Volume: {percent_s}%   {db_s} dB   Distance: {distance_s} px"
    if not hand_detected:
        line += "   (no hand - volume unchanged)"
    return line
