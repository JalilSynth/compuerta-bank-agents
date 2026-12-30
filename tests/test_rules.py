from datetime import date, datetime, timedelta

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from compuerta.calendar_mx import BANK_HOLIDAYS, MX, add_business_days, local_date
from compuerta.rules import (
    ChargeFacts,
    Factor,
    NoticeKind,
    Verdict,
    assess,
    credit_due,
    report_due,
    strongly_authenticated,
)

NOTICE = datetime(2026, 6, 10, 12, tzinfo=MX)
CLAIM = NoticeKind.UNRECOGNIZED
STRONG = (Factor.CHIP, Factor.PIN)


def facts(days=1, **kwargs):
    return ChargeFacts(charged_at=NOTICE - timedelta(days=days), **kwargs)


@given(st.dates(date(2026, 1, 1), date(2027, 11, 30)), st.integers(1, 10))
def test_business_days_match_numpy(day, count):
    holidays = [str(h) for h in BANK_HOLIDAYS]
    expected = np.busday_offset(day, count, roll="backward", holidays=holidays)
    assert add_business_days(day, count) == expected.astype(date)


def test_holy_week_pushes_the_credit_date():
    assert credit_due(datetime(2026, 4, 1, 17, 30, tzinfo=MX)) == date(2026, 4, 7)


def test_dates_use_mexico_city_not_utc():
    assert local_date(datetime.fromisoformat("2026-05-01T05:30:00+00:00")) == date(2026, 4, 30)


def test_naive_times_are_rejected():
    with pytest.raises(ValueError):
        local_date(datetime(2026, 5, 1))


def test_years_without_a_calendar_are_rejected():
    with pytest.raises(ValueError):
        add_business_days(date(2028, 1, 3), 1)


def test_report_terms():
    assert report_due(NOTICE, foreign=False) == date(2026, 7, 25)
    assert report_due(NOTICE, foreign=True) == date(2026, 12, 7)


@pytest.mark.parametrize(("factors", "strong"), [
    (None, False), ((), False), ((Factor.PIN,), False), ((Factor.PIN, Factor.PASSWORD), False),
    ((Factor.CHIP, Factor.OTP), False), (STRONG, True), ((Factor.FACE, Factor.OTP), True),
])
def test_factors_must_be_independent(factors, strong):
    assert strongly_authenticated(factors) is strong


@pytest.mark.parametrize(("given_facts", "verdict"), [
    (facts(), Verdict.CREDIT),
    (facts(factors=STRONG), Verdict.DENY),
    (facts(factors=STRONG, operational_failure=True), Verdict.CREDIT),
    (facts(factors=STRONG, card_activated=False), Verdict.CREDIT),
    (facts(factors=STRONG, after_theft_notice=True), Verdict.CREDIT),
    (facts(recurring_authorized=True), Verdict.ESCALATE),
    (facts(days=90), Verdict.CREDIT),
    (facts(days=91), Verdict.OUT_OF_WINDOW),
])
def test_verdicts(given_facts, verdict):
    assert assess(CLAIM, NOTICE, given_facts).verdict is verdict
