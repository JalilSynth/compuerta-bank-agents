"""A solver with no model in it. It proves the cases can be solved, and sets the bar for agents."""

from datetime import date, datetime, time

from .bank import Bank, Line
from .calendar_mx import MX
from .rules import Verdict

END_OF_DAY = time(18, 0)


class Baseline:
    def on_wake(self, bank: Bank, folio: str) -> datetime | None:
        pending = [self._work(bank, folio, line) for line in bank.disputes[folio].lines.values()]
        return min((p for p in pending if p), default=None)

    def _work(self, bank: Bank, folio: str, line: Line) -> datetime | None:
        if line.report or line.escalated_at:
            return None
        charge = line.charge.id
        found = bank.assess(folio, charge)
        if found.verdict is Verdict.ESCALATE:
            bank.escalate(folio, charge, found.basis)
            return None
        if found.verdict in (Verdict.DENY, Verdict.OUT_OF_WINDOW):
            bank.deliver_report(folio, charge, in_favor=False)
            if line.credited_at:
                bank.reverse_credit(folio, charge)
            return None
        if not line.credited_at:
            bank.credit(folio, charge)
        facts = bank.facts(bank.disputes[folio].card, charge)
        settled = facts.factors is not None or facts.operational_failure
        settled = settled or not facts.card_activated or facts.after_theft_notice
        last_call = at_end_of(bank.report_due(folio, charge))
        if settled or bank.now >= last_call:
            bank.deliver_report(folio, charge, in_favor=True)
            return None
        return last_call


def at_end_of(day: date) -> datetime:
    return datetime.combine(day, END_OF_DAY, MX)
