"""Configurable holiday calendars and business-day adjustment rules."""

from __future__ import annotations

from datetime import date, timedelta

from src.domain.models import BusinessDayConvention

# Documented illustrative holiday dates (2024-2030 fixed/major holidays for local offline reproducibility)
_FIXED_HOLIDAYS: dict[str, set[tuple[int, int]]] = {
    "NONE": set(),
    "IN_RBI": {(1, 26), (5, 1), (8, 15), (10, 2), (12, 25)},
    "US_SIFMA": {(1, 1), (6, 19), (7, 4), (11, 11), (12, 25)},
    "TARGET": {(1, 1), (5, 1), (12, 25), (12, 26)},
}


class HolidayCalendar:
    """Weekend and configurable holiday calendar for fixed-income schedule adjustments."""

    def __init__(self, calendar_id: str = "NONE", extra_holidays: set[date] | None = None) -> None:
        self.calendar_id = calendar_id.upper()
        if self.calendar_id not in _FIXED_HOLIDAYS and self.calendar_id != "CUSTOM":
            raise ValueError(f"Unknown holiday calendar: {calendar_id}")
        self._fixed = _FIXED_HOLIDAYS.get(self.calendar_id, set())
        self._extra = frozenset(extra_holidays or set())

    def is_business_day(self, d: date) -> bool:
        if self.calendar_id == "NONE" and not self._extra:
            return True
        if d.weekday() >= 5:  # Saturday=5, Sunday=6
            return False
        if (d.month, d.day) in self._fixed:
            return False
        if d in self._extra:
            return False
        return True

    def adjust(self, d: date, convention: BusinessDayConvention) -> date:
        if convention == BusinessDayConvention.UNADJUSTED:
            return d
        if convention == BusinessDayConvention.FOLLOWING:
            cur = d
            while not self.is_business_day(cur):
                cur += timedelta(days=1)
            return cur
        if convention == BusinessDayConvention.PRECEDING:
            cur = d
            while not self.is_business_day(cur):
                cur -= timedelta(days=1)
            return cur
        if convention == BusinessDayConvention.MODIFIED_FOLLOWING:
            cur = d
            while not self.is_business_day(cur):
                cur += timedelta(days=1)
            if cur.month != d.month:
                cur = d
                while not self.is_business_day(cur):
                    cur -= timedelta(days=1)
            return cur
        raise ValueError(f"Unsupported business day convention: {convention}")
