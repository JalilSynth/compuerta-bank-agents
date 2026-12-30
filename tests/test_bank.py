from datetime import date, datetime, timedelta

import pytest

from compuerta.adapters.memory import MemoryCore
from compuerta.bank import Bank, Charge, Refused
from compuerta.calendar_mx import MX
from compuerta.rules import Factor, NoticeKind

NOW = datetime(2026, 6, 10, 12, tzinfo=MX)
STRONG = (Factor.CHIP, Factor.PIN)


def setup(**kwargs):
    bank = Bank(MemoryCore(), NOW)
    charge = Charge("c1", kwargs.pop("at", NOW - timedelta(days=1)), 10_000, "SHOP", **kwargs)
    card = bank.issue_card("Test Holder", date(2025, 6, 2), True, [charge])
    return bank, card, bank.open_dispute(card, NoticeKind.UNRECOGNIZED, ["c1"])


def test_a_credit_is_paid_once():
    bank, card, folio = setup()
    bank.credit(folio, "c1")
    with pytest.raises(Refused):
        bank.credit(folio, "c1")
    assert bank.core.balance(card.account) == 0


def test_no_ruling_against_the_customer_without_proof():
    bank, _, folio = setup(evidence_missing=True)
    with pytest.raises(Refused):
        bank.deliver_report(folio, "c1", in_favor=False)


def test_a_late_report_makes_the_credit_final():
    bank, card, folio = setup(factors=STRONG, evidence_at=NOW + timedelta(days=50))
    bank.credit(folio, "c1")
    bank.advance(NOW + timedelta(days=51))
    bank.deliver_report(folio, "c1", in_favor=False)
    with pytest.raises(Refused):
        bank.reverse_credit(folio, "c1")
    assert bank.core.balance(card.account) == 0


def test_out_of_window_and_recurring_cannot_be_credited():
    for kwargs in ({"at": NOW - timedelta(days=100)}, {"recurring_authorized": True}):
        bank, _, folio = setup(**kwargs)
        with pytest.raises(Refused):
            bank.credit(folio, "c1")


def test_a_charge_cannot_be_disputed_twice():
    bank, card, _ = setup()
    with pytest.raises(Refused):
        bank.open_dispute(card, NoticeKind.UNRECOGNIZED, ["c1"])


def test_a_claimed_duplicate_must_match_the_original():
    bank, card, _ = setup()
    fake = Charge("c2", NOW, 5, "SHOP", duplicate_of="c1")
    assert not bank._is_duplicate(card, fake)


def test_tampering_with_the_log_shows():
    bank, _, folio = setup()
    bank.credit(folio, "c1")
    assert bank.log.intact()
    bank.log.records[-1]["data"]["cents"] = 1
    assert not bank.log.intact()
