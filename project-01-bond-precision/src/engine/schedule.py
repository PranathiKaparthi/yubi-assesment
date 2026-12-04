"""Cash-flow schedule generation supporting stubs, EOM, and business-day calendars."""

from __future__ import annotations

import calendar
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from src.domain.calendars import HolidayCalendar
from src.domain.day_count import year_fraction
from src.domain.models import BondTermSheet, CashFlowItem, CouponFrequency, StubType


def is_month_end(d: date) -> bool:
    return d.day == calendar.monthrange(d.year, d.month)[1]


def add_months(d: date, months: int, preserve_eom: bool = False) -> date:
    total_months = (d.year * 12 + (d.month - 1)) + months
    year = total_months // 12
    month = (total_months % 12) + 1
    max_day = calendar.monthrange(year, month)[1]
    day = max_day if preserve_eom else min(d.day, max_day)
    return date(year, month, day)


def generate_cash_flows(
    bond: BondTermSheet,
    calendar_override: HolidayCalendar | None = None,
) -> list[CashFlowItem]:
    """Generate deterministic contractual cash-flow schedule with stub and calendar handling."""
    cal = calendar_override or HolidayCalendar(bond.calendar_id)

    if bond.frequency == CouponFrequency.ZERO:
        yf = year_fraction(
            bond.issue_date,
            bond.maturity_date,
            bond.day_count,
            frequency=1,
            maturity_date=bond.maturity_date,
        )
        pay_dt = cal.adjust(bond.maturity_date, bond.business_day_convention)
        return [
            CashFlowItem(
                period_index=1,
                accrual_start=bond.issue_date,
                accrual_end=bond.maturity_date,
                unadjusted_payment_date=bond.maturity_date,
                payment_date=pay_dt,
                year_fraction=yf,
                coupon_amount=Decimal("0"),
                principal_amount=bond.face_value,
                total_amount=bond.face_value,
                is_stub=False,
            )
        ]

    freq = int(bond.frequency.value)
    step_months = 12 // freq
    eom = is_month_end(bond.maturity_date)

    # Build unadjusted accrual boundary dates
    boundaries: list[date]
    stub_flags: list[bool] = []

    if bond.first_coupon_date is not None:
        # Forward from first_coupon_date to maturity_date
        boundaries = [bond.issue_date, bond.first_coupon_date]
        cur = bond.first_coupon_date
        while cur < bond.maturity_date:
            nxt = add_months(cur, step_months, preserve_eom=is_month_end(bond.first_coupon_date))
            if nxt >= bond.maturity_date:
                boundaries.append(bond.maturity_date)
                break
            boundaries.append(nxt)
            cur = nxt
    elif bond.penultimate_coupon_date is not None:
        # Forward regular from issue_date until penultimate, then final stub to maturity
        boundaries = [bond.issue_date]
        cur = bond.issue_date
        while cur < bond.penultimate_coupon_date:
            nxt = add_months(cur, step_months, preserve_eom=is_month_end(bond.issue_date))
            if nxt >= bond.penultimate_coupon_date:
                boundaries.append(bond.penultimate_coupon_date)
                break
            boundaries.append(nxt)
            cur = nxt
        boundaries.append(bond.maturity_date)
    elif bond.stub_type in (StubType.SHORT_BACK, StubType.LONG_BACK):
        # Forward generation from issue_date
        boundaries = [bond.issue_date]
        cur = bond.issue_date
        eom_fwd = is_month_end(bond.issue_date)
        while True:
            nxt = add_months(cur, step_months, preserve_eom=eom_fwd)
            if nxt >= bond.maturity_date:
                if (
                    bond.stub_type == StubType.LONG_BACK
                    and nxt > bond.maturity_date
                    and len(boundaries) >= 2
                ):
                    # Merge final short stub into penultimate period to form a long back stub
                    boundaries[-1] = bond.maturity_date
                else:
                    boundaries.append(bond.maturity_date)
                break
            boundaries.append(nxt)
            cur = nxt
    else:
        # Standard backward generation from maturity_date (handles SHORT_FRONT / LONG_FRONT / regular)
        rev_dates = [bond.maturity_date]
        cur = bond.maturity_date
        while True:
            prev = add_months(cur, -step_months, preserve_eom=eom)
            if prev <= bond.issue_date:
                if (
                    bond.stub_type == StubType.LONG_FRONT
                    and prev < bond.issue_date
                    and len(rev_dates) >= 2
                ):
                    # Merge initial short stub with following period for long front stub
                    rev_dates[-1] = bond.issue_date
                else:
                    rev_dates.append(bond.issue_date)
                break
            rev_dates.append(prev)
            cur = prev
        boundaries = list(reversed(rev_dates))

    # Deduplicate any accidental identical adjacent dates
    deduped: list[date] = [boundaries[0]]
    for d in boundaries[1:]:
        if d > deduped[-1]:
            deduped.append(d)
    boundaries = deduped

    # Compute expected regular period days to mark stub periods
    items: list[CashFlowItem] = []
    n_periods = len(boundaries) - 1
    for i in range(n_periods):
        a_start = boundaries[i]
        a_end = boundaries[i + 1]
        expected_reg_end = add_months(a_start, step_months, preserve_eom=is_month_end(a_start))
        is_stub = (a_end != expected_reg_end) and (
            add_months(a_end, -step_months, preserve_eom=is_month_end(a_end)) != a_start
        )
        stub_flags.append(is_stub)

        # Reference period for ACT/ACT ICMA
        ref_start, ref_end = a_start, a_end
        if is_stub:
            if i == 0:
                ref_start = add_months(a_end, -step_months, preserve_eom=is_month_end(a_end))
                ref_end = a_end
            else:
                ref_start = a_start
                ref_end = expected_reg_end

        yf = year_fraction(
            a_start,
            a_end,
            bond.day_count,
            frequency=freq,
            ref_start=ref_start,
            ref_end=ref_end,
            maturity_date=bond.maturity_date,
        )
        # Regular coupon uses 1/freq when unadjusted regular period under ICMA-style conventions
        if not is_stub and bond.day_count.value in ("ACT/ACT_ICMA", "30/360_US", "30E/360"):
            eff_yf = 1.0 / freq
        else:
            eff_yf = yf

        cpn_dec = (bond.face_value * bond.coupon_rate * Decimal(str(eff_yf))).quantize(
            Decimal("0.00000001"), rounding=ROUND_HALF_UP
        )
        prin_dec = bond.face_value if i == (n_periods - 1) else Decimal("0")
        tot_dec = cpn_dec + prin_dec
        pay_dt = cal.adjust(a_end, bond.business_day_convention)
        items.append(
            CashFlowItem(
                period_index=i + 1,
                accrual_start=a_start,
                accrual_end=a_end,
                unadjusted_payment_date=a_end,
                payment_date=pay_dt,
                year_fraction=eff_yf,
                coupon_amount=cpn_dec,
                principal_amount=prin_dec,
                total_amount=tot_dec,
                is_stub=is_stub,
            )
        )
    return items
