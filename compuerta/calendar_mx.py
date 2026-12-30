"""Mexican banking calendar.

"Dia Habil" in Banxico Circular 34/2010 is any day on which banks are not required to close
under CNBV rules. The CNBV publishes the closures yearly in the DOF; the dates below were
transcribed from press reports of those notices (see docs/rules.md).
"""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

MX = ZoneInfo("America/Mexico_City")

BANK_HOLIDAYS = frozenset(
    date.fromisoformat(d)
    for d in (
        # 2026
        "2026-01-01", "2026-02-02", "2026-03-16", "2026-04-02", "2026-04-03", "2026-05-01",
        "2026-09-16", "2026-11-02", "2026-11-16", "2026-12-12", "2026-12-25",
        # 2027
        "2027-01-01", "2027-02-01", "2027-03-15", "2027-03-25", "2027-03-26", "2027-05-01",
        "2027-09-16", "2027-11-02", "2027-11-15", "2027-12-12", "2027-12-25",
    )
)
COVERED_YEARS = frozenset({2026, 2027})


def local_date(moment: datetime) -> date:
    if moment.tzinfo is None:
        raise ValueError("naive datetime: every timestamp in the bank carries a time zone")
    return moment.astimezone(MX).date()


def is_business_day(day: date) -> bool:
    if day.year not in COVERED_YEARS:
        raise ValueError(f"no CNBV calendar loaded for {day.year}")
    return day.weekday() < 5 and day not in BANK_HOLIDAYS


def add_business_days(day: date, count: int) -> date:
    """The count-th business day strictly after `day`."""
    if count < 1:
        raise ValueError("count must be at least 1")
    while count:
        day += timedelta(days=1)
        count -= is_business_day(day)
    return day
