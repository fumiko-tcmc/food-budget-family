"""Billing cycle (11th to next month's 10th) and budget pace calculations."""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from config import CLOSING_DAY, DEFAULT_MONTHLY_BUDGET, WEEKDAY_NAMES_JA

JST = timezone(timedelta(hours=9))


def today_jst() -> date:
    """Return today's date in Japan Standard Time."""
    return datetime.now(JST).date()


def get_cycle_key_for_date(target_date: date, closing_day: int = CLOSING_DAY) -> str:
    """Return cycle key 'YYYY-MM' for a given date under closing_day rule.

    Example (closing_day=10):
      2026-11-11 .. 2026-12-10 -> '2026-12'
      2026-12-11 .. 2027-01-10 -> '2027-01'
    """
    if target_date.day <= closing_day:
        return f"{target_date.year:04d}-{target_date.month:02d}"
    year = target_date.year
    month = target_date.month + 1
    if month > 12:
        year += 1
        month = 1
    return f"{year:04d}-{month:02d}"


def get_cycle_range(cycle_key: str, closing_day: int = CLOSING_DAY) -> tuple[date, date]:
    """Return (start_date, end_date) inclusive for a cycle_key 'YYYY-MM'."""
    year_str, month_str = cycle_key.split("-")
    year, month = int(year_str), int(month_str)

    end_last_day = calendar.monthrange(year, month)[1]
    end_date = date(year, month, min(closing_day, end_last_day))

    prev_year = year
    prev_month = month - 1
    if prev_month < 1:
        prev_year -= 1
        prev_month = 12

    prev_last_day = calendar.monthrange(prev_year, prev_month)[1]
    start_day = min(closing_day + 1, prev_last_day)
    start_date = date(prev_year, prev_month, start_day)
    return start_date, end_date


def format_cycle_label(cycle_key: str, closing_day: int = CLOSING_DAY) -> str:
    """Human-friendly cycle label like '2026年12月度（11/11〜12/10）'."""
    year_str, month_str = cycle_key.split("-")
    start_date, end_date = get_cycle_range(cycle_key, closing_day)
    return f"{int(year_str)}年{int(month_str)}月度（{start_date.month}/{start_date.day}〜{end_date.month}/{end_date.day}）"


def list_recent_cycle_keys(
    reference_date: date | None = None,
    months_back: int = 11,
    closing_day: int = CLOSING_DAY,
) -> list[str]:
    """Return cycle keys ordered newest-first from current cycle backwards."""
    ref = reference_date or today_jst()
    current = get_cycle_key_for_date(ref, closing_day)
    year, month = map(int, current.split("-"))
    keys: list[str] = []
    for _ in range(months_back + 1):
        keys.append(f"{year:04d}-{month:02d}")
        month -= 1
        if month < 1:
            year -= 1
            month = 12
    return keys


def is_weekday_contact(purchase_date: date) -> bool:
    """Return True if purchase_date is Mon(0) through Thu(3)."""
    return purchase_date.weekday() in (0, 1, 2, 3)


def format_date_with_weekday(d: date) -> str:
    """Format date as '12/07(月)'."""
    return f"{d.month}/{d.day}({WEEKDAY_NAMES_JA[d.weekday()]})"


@dataclass
class CycleProgress:
    cycle_key: str
    label: str
    start_date: date
    end_date: date
    budget: int
    total_spent: int
    remaining_budget: int  # 豪華外食確定枠（赤字時はマイナス値）
    luxury_dining_budget: int  # 0円下限の確定外食枠
    burn_rate_pct: float
    total_days: int
    elapsed_days: int
    remaining_days: int
    ideal_rate_pct: float
    ideal_spend: int
    pace_diff: int  # actual - ideal (プラスは使いすぎ傾向)
    status_code: str  # 'good' | 'warn' | 'over'
    status_label: str  # '順調' | '警戒' | 'オーバー'
    is_closed: bool


def calculate_cycle_progress(
    cycle_key: str,
    total_spent: int,
    budget: int = DEFAULT_MONTHLY_BUDGET,
    as_of: date | None = None,
    closing_day: int = CLOSING_DAY,
) -> CycleProgress:
    """Calculate full budget progress and pace status for a billing cycle."""
    ref = as_of or today_jst()
    start_date, end_date = get_cycle_range(cycle_key, closing_day)
    total_days = (end_date - start_date).days + 1

    if ref < start_date:
        elapsed_days = 0
        remaining_days = total_days
        is_closed = False
    elif ref > end_date:
        elapsed_days = total_days
        remaining_days = 0
        is_closed = True
    else:
        elapsed_days = (ref - start_date).days + 1
        remaining_days = (end_date - ref).days
        is_closed = False

    safe_budget = max(budget, 1)
    burn_rate_pct = round((total_spent / safe_budget) * 100.0, 1)
    ideal_rate_pct = round((elapsed_days / total_days) * 100.0, 1)
    ideal_spend = int(round(budget * (elapsed_days / total_days)))
    remaining_budget = budget - total_spent
    luxury_dining_budget = max(remaining_budget, 0)
    pace_diff = total_spent - ideal_spend

    # Status evaluation:
    # - over: total_spent > budget
    # - warn: burn_rate_pct > ideal_rate_pct + 5.0 (allow small 5% cushion for weekend bulk buying)
    # - good: otherwise
    if total_spent > budget:
        status_code = "over"
        status_label = "オーバー"
    elif is_closed:
        status_code = "good"
        status_label = "確定"
    elif burn_rate_pct > ideal_rate_pct + 5.0:
        status_code = "warn"
        status_label = "警戒"
    else:
        status_code = "good"
        status_label = "順調"

    return CycleProgress(
        cycle_key=cycle_key,
        label=format_cycle_label(cycle_key, closing_day),
        start_date=start_date,
        end_date=end_date,
        budget=budget,
        total_spent=total_spent,
        remaining_budget=remaining_budget,
        luxury_dining_budget=luxury_dining_budget,
        burn_rate_pct=burn_rate_pct,
        total_days=total_days,
        elapsed_days=elapsed_days,
        remaining_days=remaining_days,
        ideal_rate_pct=ideal_rate_pct,
        ideal_spend=ideal_spend,
        pace_diff=pace_diff,
        status_code=status_code,
        status_label=status_label,
        is_closed=is_closed,
    )
