"""Unit tests for day-count conventions, holiday calendars, and stub schedules."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from src.domain.calendars import HolidayCalendar
from src.domain.day_count import year_fraction
from src.domain.models import (
    BondTermSheet,
    BusinessDayConvention,
    CouponFrequency,
    DayCountConvention,
    StubType,
)
from src.engine.schedule import generate_cash_flows


def test_day_count_conventions_including_leap_year_and_feb_eom() -> None:
    # Leap year 2024 under ACT/ACT_ISDA
    assert abs(year_fraction(date(2024, 1, 1), date(2025, 1, 1), DayCountConvention.ACT_ACT_ISDA) - 1.0) < 1e-12
    assert abs(year_fraction(date(2024, 1, 1), date(2024, 7, 1), DayCountConvention.ACT_ACT_ISDA) - 182 / 366.0) < 1e-12
    # ACT/360 and ACT/365_FIXED
    assert abs(year_fraction(date(2025, 1, 1), date(2025, 7, 1), DayCountConvention.ACT_360) - 181 / 360.0) < 1e-12
    assert abs(year_fraction(date(2025, 1, 1), date(2025, 7, 1), DayCountConvention.ACT_365_FIXED) - 181 / 365.0) < 1e-12
    # 30/360 US Feb EOM rule
    assert abs(year_fraction(date(2024, 2, 29), date(2025, 2, 28), DayCountConvention.THIRTY_360_US) - 1.0) < 1e-12
    # 30E/360
    assert abs(year_fraction(date(2025, 1, 31), date(2025, 2, 28), DayCountConvention.THIRTY_E_360) - 28 / 360.0) < 1e-12


def test_holiday_calendar_and_business_day_adjustments() -> None:
    cal = HolidayCalendar("IN_RBI")
    # 2025-08-15 is Friday Independence Day holiday in India -> FOLLOWING moves to Monday 2025-08-18
    assert cal.is_business_day(date(2025, 8, 15)) is False
    assert cal.adjust(date(2025, 8, 15), BusinessDayConvention.FOLLOWING) == date(2025, 8, 18)
    # Month-end weekend: 2025-05-31 is Saturday -> MODIFIED_FOLLOWING rolls back to Friday 2025-05-30
    assert cal.adjust(date(2025, 5, 31), BusinessDayConvention.MODIFIED_FOLLOWING) == date(2025, 5, 30)
    assert cal.adjust(date(2025, 5, 31), BusinessDayConvention.PRECEDING) == date(2025, 5, 30)


def test_short_and_long_stub_schedules() -> None:
    short_front = BondTermSheet(
        instrument_id="STUB-SF",
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.06"),
        issue_date=date(2025, 3, 1),
        settlement_date=date(2025, 3, 15),
        maturity_date=date(2027, 6, 30),
        frequency=CouponFrequency.SEMI_ANNUAL,
        stub_type=StubType.SHORT_FRONT,
    )
    cfs_sf = generate_cash_flows(short_front)
    assert cfs_sf[0].is_stub is True
    assert cfs_sf[0].accrual_end == date(2025, 6, 30)

    long_front = short_front.model_copy(update={"instrument_id": "STUB-LF", "stub_type": StubType.LONG_FRONT})
    cfs_lf = generate_cash_flows(long_front)
    assert cfs_lf[0].is_stub is True
    assert cfs_lf[0].accrual_end == date(2025, 12, 31)

    short_back = BondTermSheet(
        instrument_id="STUB-SB",
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.06"),
        issue_date=date(2025, 1, 15),
        settlement_date=date(2025, 2, 1),
        maturity_date=date(2026, 9, 15),
        frequency=CouponFrequency.SEMI_ANNUAL,
        stub_type=StubType.SHORT_BACK,
    )
    cfs_sb = generate_cash_flows(short_back)
    assert cfs_sb[-1].is_stub is True
    assert cfs_sb[-1].accrual_start == date(2026, 7, 15)

    with pytest.raises(ValueError):
        year_fraction(date(2025, 5, 1), date(2025, 4, 1), DayCountConvention.ACT_365_FIXED)
