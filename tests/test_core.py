from __future__ import annotations

import math

import pytest

from hand_gesture_volume_control.core import (
    MAX_DISTANCE,
    MIN_DISTANCE,
    apply_smoothing,
    clamp,
    distance_to_volume,
    format_status_line,
    validate_distance_range,
    validate_smoothing,
    validate_volume_range,
)


# ------------------------------- clamp ------------------------------------

@pytest.mark.parametrize(
    ("value", "lower", "upper", "expected"),
    [
        (0, 0, 10, 0),
        (10, 0, 10, 10),          # upper boundary inclusive
        (0, 0, 10, 0),            # lower boundary inclusive
        (10, 0, 10, 10),
        (5, 0, 10, 5),
        (-1, 0, 10, 0),
        (11, 0, 10, 10),
        (-999.5, -10, 10, -10),
        (999.5, -10, 10, 10),
        (1.5, 1.5, 1.5, 1.5),     # lower == upper valid
        (-3, -3, -3, -3),
        (0.25, 0, 1, 0.25),
        (1, 0, 1, 1),
    ],
)
def test_clamp_boundaries_and_clamping(value, lower, upper, expected):
    assert clamp(value, lower, upper) == expected


def test_clamp_preserves_in_range_float_and_returns_float():
    result = clamp(3, 0, 5)
    assert result == 3.0
    assert isinstance(result, float)


@pytest.mark.parametrize(
    ("value", "lower", "upper"),
    [
        (0, 1, -1),
        (0, 10, 0),
        (1, 2, 1),
        (0, 5, 4),
        (0, -1, -2),
    ],
)
def test_clamp_invalid_ranges_raise(value, lower, upper):
    with pytest.raises(ValueError):
        clamp(value, lower, upper)


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf, "nan", "inf", None, "x", True])
def test_clamp_rejects_non_finite_or_non_numeric_value(bad):
    with pytest.raises(ValueError):
        clamp(bad, 0, 1)


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf, None, "x", True])
def test_clamp_rejects_non_finite_or_non_numeric_bounds(bad):
    with pytest.raises(ValueError):
        clamp(0.5, bad, 1)
    with pytest.raises(ValueError):
        clamp(0.5, 0, bad)


def test_clamp_rejects_overflow_numeric_value():
    with pytest.raises(ValueError):
        clamp(10**10000, 0, 1)


# ------------------------- distance_to_volume -----------------------------

def test_original_defaults_are_30_to_250():
    assert MIN_DISTANCE == 30.0
    assert MAX_DISTANCE == 250.0
    assert distance_to_volume(MIN_DISTANCE, -65.25, 0.0) == -65.25
    assert distance_to_volume(MAX_DISTANCE, -65.25, 0.0) == 0.0


def test_distance_mapping_min_max_midpoint_and_clamps():
    vol_min, vol_max = -65.25, 0.0
    assert distance_to_volume(30, vol_min, vol_max) == pytest.approx(vol_min)
    assert distance_to_volume(250, vol_min, vol_max) == pytest.approx(vol_max)
    assert distance_to_volume(140, vol_min, vol_max) == pytest.approx(vol_min / 2)
    assert distance_to_volume(30 + (250 - 30) / 2, vol_min, vol_max) == pytest.approx(vol_min / 2)

    assert distance_to_volume(0, vol_min, vol_max) == pytest.approx(vol_min)       # short pinch clamps
    assert distance_to_volume(-100, vol_min, vol_max) == pytest.approx(vol_min)
    assert distance_to_volume(250, vol_min, vol_max) == pytest.approx(vol_max)
    assert distance_to_volume(1000, vol_min, vol_max) == pytest.approx(vol_max)    # wide spread clamps


def test_distance_mapping_exact_boundaries_and_output_range():
    assert distance_to_volume(30, 0, 100) == 0
    assert distance_to_volume(250, 0, 100) == 100
    assert distance_to_volume(29.999, 0, 100) == 0
    assert distance_to_volume(250.001, 0, 100) == 100
    assert distance_to_volume(140, 0, 100) == pytest.approx(50)
    assert distance_to_volume(140, -20, 20) == pytest.approx(0)


def test_distance_mapping_custom_source_range():
    assert distance_to_volume(40, -60, -10, min_distance=40, max_distance=240) == -60
    assert distance_to_volume(240, -60, -10, min_distance=40, max_distance=240) == -10
    assert distance_to_volume(140, -60, -10, min_distance=40, max_distance=240) == pytest.approx(-35)
    assert distance_to_volume(39, -60, -10, min_distance=40, max_distance=240) == -60
    assert distance_to_volume(241, -60, -10, min_distance=40, max_distance=240) == -10


def test_distance_mapping_allows_equal_output_limits_but_requires_source_range():
    assert distance_to_volume(100, 5, 5) == 5
    assert distance_to_volume(1000, 5, 5, min_distance=30, max_distance=250) == 5
    with pytest.raises(ValueError):
        distance_to_volume(100, 5, 5, min_distance=250, max_distance=30)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"min_distance": 250, "max_distance": 30},
        {"min_distance": 30, "max_distance": 30},
    ],
)
def test_distance_mapping_invalid_source_ranges(kwargs):
    with pytest.raises(ValueError):
        distance_to_volume(100, -65, 0, **kwargs)


def test_distance_mapping_vol_min_greater_than_vol_max_raises():
    with pytest.raises(ValueError):
        distance_to_volume(100, 0, -65)
    with pytest.raises(ValueError):
        distance_to_volume(100, 1, 0)


def test_distance_mapping_min_distance_negative_or_equal_or_greater_max_raises():
    with pytest.raises(ValueError):
        distance_to_volume(100, -65, 0, min_distance=-1, max_distance=250)
    with pytest.raises(ValueError):
        distance_to_volume(100, -65, 0, min_distance=250, max_distance=250)
    with pytest.raises(ValueError):
        distance_to_volume(100, -65, 0, min_distance=251, max_distance=250)


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf, None, "x", True])
def test_distance_mapping_rejects_non_finite_or_non_numeric(bad):
    with pytest.raises(ValueError):
        distance_to_volume(bad, -65, 0)
    with pytest.raises(ValueError):
        distance_to_volume(100, bad, 0)
    with pytest.raises(ValueError):
        distance_to_volume(100, -65, bad)
    with pytest.raises(ValueError):
        distance_to_volume(100, -65, 0, min_distance=bad, max_distance=250)
    with pytest.raises(ValueError):
        distance_to_volume(100, -65, 0, min_distance=30, max_distance=bad)


# ----------------------------- smoothing ----------------------------------

def test_smoothing_disabled_returns_current():
    assert apply_smoothing(10, 20, 0.0) == 20
    assert apply_smoothing(10, 20, 0) == 20
    assert apply_smoothing(None, 20, 0.0) == 20
    assert apply_smoothing(None, 20, 1.0) == 20


def test_smoothing_boundaries_and_blend():
    assert apply_smoothing(10, 20, 1.0) == 10       # maximum smoothing keeps previous
    assert apply_smoothing(10, 20, 1) == 10
    assert apply_smoothing(10, 20, 0.5) == pytest.approx(15)
    assert apply_smoothing(10, 20, 0.25) == pytest.approx(17.5)
    assert apply_smoothing(10, 20, 0.75) == pytest.approx(12.5)
    assert apply_smoothing(-10, 10, 0.5) == pytest.approx(0)
    assert apply_smoothing(None, 42, 0.9) == 42     # first reading has no previous


def test_smoothing_returns_new_finite_float_and_does_not_mutate():
    previous = 10.0
    current = 20.0
    result = apply_smoothing(previous, current, 0.3)
    assert result == pytest.approx(17.0)
    assert previous == 10.0
    assert current == 20.0
    assert isinstance(result, float)


@pytest.mark.parametrize("bad_smoothing", [-0.1, 1.1, 2, -1, math.nan, math.inf, -math.inf, None, "x", True])
def test_smoothing_rejects_invalid_smoothing(bad_smoothing):
    with pytest.raises(ValueError):
        apply_smoothing(10, 20, bad_smoothing)


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf, None, "x", True])
def test_smoothing_rejects_invalid_current(bad):
    with pytest.raises(ValueError):
        apply_smoothing(10, bad, 0.5)


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf, "x", True])
def test_smoothing_rejects_invalid_previous_when_present(bad):
    with pytest.raises(ValueError):
        apply_smoothing(bad, 20, 0.5)
    # previous=None is the one valid absence sentinel.


def test_smoothing_previous_none_does_not_validate_placeholder():
    assert apply_smoothing(None, 1, 1) == 1


# --------------------------- range validators -----------------------------

def test_validate_distance_range():
    validate_distance_range(30, 250)
    validate_distance_range(0, 1)
    with pytest.raises(ValueError):
        validate_distance_range(250, 30)
    with pytest.raises(ValueError):
        validate_distance_range(30, 30)
    with pytest.raises(ValueError):
        validate_distance_range(-1, 30)
    with pytest.raises(ValueError):
        validate_distance_range(math.nan, 30)


def test_validate_volume_range():
    validate_volume_range(-65, 0)
    with pytest.raises(ValueError):
        validate_volume_range(0, -65)
    with pytest.raises(ValueError):
        validate_volume_range(0, 0)
    with pytest.raises(ValueError):
        validate_volume_range(math.nan, 0)


def test_validate_smoothing():
    validate_smoothing(0)
    validate_smoothing(1)
    validate_smoothing(0.5)
    with pytest.raises(ValueError):
        validate_smoothing(-0.01)
    with pytest.raises(ValueError):
        validate_smoothing(1.01)


# ------------------------------ formatting --------------------------------

def test_format_status_line_contains_percent_db_distance():
    line = format_status_line(45.0, -23.5, 123.4)
    assert "45.0%" in line
    assert "-23.5 dB" in line
    assert "123.4 px" in line
    assert "Volume:" in line
    assert "Distance:" in line


def test_format_status_line_no_hand_and_unknown_values():
    line = format_status_line(45.0, -23.5, None, hand_detected=False)
    assert "45.0%" in line
    assert "-23.5 dB" in line
    assert "-- px" in line
    assert "no hand" in line
    assert "volume unchanged" in line
    unknown = format_status_line(None, None, None, hand_detected=False)
    assert "n/a%" in unknown
    assert "n/a dB" in unknown
    assert "-- px" in unknown
    assert unknown == (
        "Volume: n/a%   n/a dB   Distance: -- px   (no hand - volume unchanged)"
    )
