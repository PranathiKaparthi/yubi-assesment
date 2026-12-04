"""Exact day-count convention implementations for fixed-income accrual and discounting."""

from __future__ import annotations

import calendar
from datetime import date

from src.domain.models import DayCountConvention


def is_leap_year(year: int) -> bool:
    return calendar.isleap(year)


def is_end_of_february(d: date) -> bool:
    last_day = 29 if is_leap_year(d.year) else 28
    return d.month == 2 and d.day == last_day


def year_fraction(
    start_date: date,
    end_date: date,
    convention: DayCountConvention,
    frequency: int = 2,
    ref_start: date | None = None,
    ref_end: date | None = None,
    maturity_date: date | None = None,
) -> float:
    """Compute exact year fraction between start_date and end_date per ISDA/ICMA conventions."""
    if end_date < start_date:
        raise ValueError(f"end_date ({end_date}) precedes start_date ({start_date}).")
    if end_date == start_date:
        return 0.0

    if convention == DayCountConvention.ACT_360:
        return (end_date - start_date).days / 360.0

    if convention == DayCountConvention.ACT_365_FIXED:
        return (end_date - start_date).days / 365.0

    if convention == DayCountConvention.ACT_ACT_ISDA:
        if start_date.year == end_date.year:
            denom = 366.0 if is_leap_year(start_date.year) else 365.0
            return (end_date - start_date).days / denom
        # Split across calendar year boundaries
        total = 0.0
        cur_start = start_date
        for yr in range(start_date.year, end_date.year + 1):
            yr_end = date(yr + 1, 1, 1) if yr < end_date.year else end_date
            denom = 366.0 if is_leap_year(yr) else 365.0
            total += (yr_end - cur_start).days / denom
            cur_start = yr_end
        return total

    if convention == DayCountConvention.ACT_ACT_ICMA:
        freq = max(1, frequency)
        r_start = ref_start or start_date
        r_end = ref_end or end_date
        period_days = (r_end - r_start).days
        if period_days <= 0:
            return (end_date - start_date).days / 365.25
        return (end_date - start_date).days / (freq * period_days)

    if convention == DayCountConvention.THIRTY_360_US:
        d1, m1, y1 = start_date.day, start_date.month, start_date.year
        d2, m2, y2 = end_date.day, end_date.month, end_date.year
        feb_eom_1 = is_end_of_february(start_date)
        feb_eom_2 = is_end_of_february(end_date)
        if feb_eom_1 and feb_eom_2:
            d2 = 30
        if feb_eom_1:
            d1 = 30
        if d2 == 31 and d1 >= 30:
            d2 = 30
        if d1 == 31:
            d1 = 30
        return (360 * (y2 - y1) + 30 * (m2 - m1) + (d2 - d1)) / 360.0

    if convention == DayCountConvention.THIRTY_E_360:
        d1 = min(start_date.day, 30)
        d2 = min(end_date.day, 30)
        return (
            360 * (end_date.year - start_date.year)
            + 30 * (end_date.month - start_date.month)
            + (d2 - d1)
        ) / 360.0

    if convention == DayCountConvention.THIRTY_E_360_ISDA:
        d1, m1, y1 = start_date.day, start_date.month, start_date.year
        d2, m2, y2 = end_date.day, end_date.month, end_date.year
        if d1 == calendar.monthrange(y1, m1)[1]:
            d1 = 30
        is_mat = maturity_date is not None and end_date == maturity_date and m2 == 2
        if not is_mat and d2 == calendar.monthrange(y2, m2)[1]:
            d2 = 30
        return (360 * (y2 - y1) + 30 * (m2 - m1) + (d2 - d1)) / 360.0

    raise ValueError(f"Unsupported day count convention: {convention}")
