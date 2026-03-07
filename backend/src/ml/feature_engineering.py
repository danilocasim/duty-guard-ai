from __future__ import annotations

import itertools
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass(frozen=True)
class ShiftWindow:
    start_time: datetime
    end_time: datetime


@dataclass(frozen=True)
class FeatureVector:
    rolling_7d_hours: float
    rolling_14d_hours: float
    rolling_28d_hours: float
    consecutive_shifts: int
    min_rest_gap_hours_7d: float | None


def calculate_rolling_hours(shifts: Iterable[ShiftWindow], days: int, end_time: datetime | None = None) -> float:
    window_end = end_time or datetime.utcnow()
    window_start = window_end - timedelta(days=days)
    total_hours = 0.0
    for shift in shifts:
        if shift.end_time < window_start or shift.start_time > window_end:
            continue
        overlap_start = max(shift.start_time, window_start)
        overlap_end = min(shift.end_time, window_end)
        total_hours += (overlap_end - overlap_start).total_seconds() / 3600
    return round(total_hours, 2)


def calculate_consecutive_shifts(shifts: Iterable[ShiftWindow]) -> int:
    ordered = sorted(shifts, key=lambda s: s.start_time)
    if not ordered:
        return 0
    streak = 1
    max_streak = 1
    for prev, current in itertools.pairwise(ordered):
        gap = (current.start_time - prev.end_time).total_seconds() / 3600
        if gap <= 12:
            streak += 1
        else:
            streak = 1
        max_streak = max(max_streak, streak)
    return max_streak


def calculate_min_rest_gap_hours(shifts: Iterable[ShiftWindow], days: int) -> float | None:
    ordered = sorted(shifts, key=lambda s: s.start_time)
    if len(ordered) < 2:
        return None
    cutoff = datetime.utcnow() - timedelta(days=days)
    gaps = []
    for prev, current in itertools.pairwise(ordered):
        if current.start_time < cutoff:
            continue
        gap_hours = (current.start_time - prev.end_time).total_seconds() / 3600
        gaps.append(gap_hours)
    return min(gaps) if gaps else None


def build_feature_vector(shifts: Iterable[ShiftWindow]) -> FeatureVector:
    return FeatureVector(
        rolling_7d_hours=calculate_rolling_hours(shifts, 7),
        rolling_14d_hours=calculate_rolling_hours(shifts, 14),
        rolling_28d_hours=calculate_rolling_hours(shifts, 28),
        consecutive_shifts=calculate_consecutive_shifts(shifts),
        min_rest_gap_hours_7d=calculate_min_rest_gap_hours(shifts, 7),
    )
