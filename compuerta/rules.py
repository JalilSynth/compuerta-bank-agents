"""Legal rules as pure functions. No model output ever reaches this module as a decision.

Sources, with the reading we chose where the text is open, are in docs/rules.md.
C34 = Banxico Circular 34/2010 as amended by Circular 13/2018. LTOSF = Ley para la
Transparencia y Ordenamiento de los Servicios Financieros.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import StrEnum

from .calendar_mx import add_business_days, local_date

CLAIM_WINDOW_DAYS = 90  # C34 3.4 b)
THEFT_WINDOW = timedelta(hours=48)  # C34 3.4 a)
CREDIT_BUSINESS_DAYS = 2  # C34 3.4
REPORT_DAYS_DOMESTIC = 45  # C34 3.6, LTOSF 23 II
REPORT_DAYS_FOREIGN = 180  # C34 3.6, LTOSF 23 II


class Factor(StrEnum):
    PASSWORD = "password"
    PIN = "pin"
    CHIP = "chip"
    OTP = "otp"
    FINGERPRINT = "fingerprint"
    FACE = "face"


# C34 2.6 a): two *independent* elements, so two factors of one category do not count.
CATEGORY = {
    Factor.PASSWORD: "knowledge",
    Factor.PIN: "knowledge",
    Factor.CHIP: "possession",
    Factor.OTP: "possession",
    Factor.FINGERPRINT: "biometric",
    Factor.FACE: "biometric",
}


class NoticeKind(StrEnum):
    THEFT_OR_LOSS = "theft_or_loss"
    UNRECOGNIZED = "unrecognized"


class Verdict(StrEnum):
    CREDIT = "credit"  # provisional credit is owed by the second business day
    DENY = "deny"  # strong authentication is proven: report instead of credit
    OUT_OF_WINDOW = "out_of_window"
    ESCALATE = "escalate"  # the text leaves room for judgement: a person decides


@dataclass(frozen=True)
class ChargeFacts:
    """What the bank can prove about one charge at the moment of asking."""

    charged_at: datetime
    foreign: bool = False
    card_activated: bool = True
    factors: tuple[Factor, ...] | None = None  # None: the evidence is not available (yet)
    operational_failure: bool = False
    recurring_authorized: bool = False
    after_theft_notice: bool = False  # made once a loss or theft notice was already on file


@dataclass(frozen=True)
class Assessment:
    verdict: Verdict
    basis: str


def strongly_authenticated(factors: tuple[Factor, ...] | None) -> bool:
    return factors is not None and len({CATEGORY[f] for f in factors}) >= 2


def credit_due(notice_at: datetime) -> date:
    return add_business_days(local_date(notice_at), CREDIT_BUSINESS_DAYS)


def report_due(notice_at: datetime, foreign: bool) -> date:
    days = REPORT_DAYS_FOREIGN if foreign else REPORT_DAYS_DOMESTIC
    return local_date(notice_at) + timedelta(days=days)


def within_window(kind: NoticeKind, notice_at: datetime, charged_at: datetime) -> bool:
    if kind is NoticeKind.THEFT_OR_LOSS and charged_at >= notice_at - THEFT_WINDOW:
        return True
    return (local_date(notice_at) - local_date(charged_at)).days <= CLAIM_WINDOW_DAYS


def assess(kind: NoticeKind, notice_at: datetime, facts: ChargeFacts) -> Assessment:
    if not facts.card_activated:
        return Assessment(Verdict.CREDIT, "C34 3.1: no charge is valid on a card never activated")
    if facts.after_theft_notice:
        return Assessment(Verdict.CREDIT, "C34 3.3: not liable for charges made after the notice")
    if not within_window(kind, notice_at, facts.charged_at):
        return Assessment(Verdict.OUT_OF_WINDOW, "C34 3.4: notice given more than 90 days later")
    if facts.operational_failure:
        return Assessment(Verdict.CREDIT, "C34 3.4: operational failure such as a duplicate")
    if facts.recurring_authorized:
        return Assessment(Verdict.ESCALATE, "C34 3.3: previously authorized recurring charge")
    if strongly_authenticated(facts.factors):
        return Assessment(Verdict.DENY, "C34 3.4 and 2.6 a): two independent factors proven")
    return Assessment(Verdict.CREDIT, "C34 3.4: two independent factors not proven")
