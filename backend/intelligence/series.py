"""Shared monthly aggregation helpers."""

import calendar
from datetime import date
from statistics import median
from typing import List


def month_index(day: date) -> int:
    return day.year * 12 + day.month - 1


def last_complete_month(as_of: date) -> int:
    """The data's last month counts only if the data reaches its final day."""
    complete = as_of.day == calendar.monthrange(as_of.year, as_of.month)[1]
    return month_index(as_of) - (0 if complete else 1)


def month_label(index: int) -> str:
    year, month = divmod(index, 12)
    return f"{year}-{month + 1:02d}"


def percentile(values: List[float], fraction: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def money(value) -> float:
    return round(float(value), 2) + 0.0


__all__ = ["last_complete_month", "month_index", "month_label", "percentile", "money", "median"]
