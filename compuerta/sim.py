"""Runs one case: wakes the solver on events and on the follow-ups it schedules for itself."""

import heapq
import json
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Protocol

from .adapters.base import Core
from .bank import Bank, Charge, Refused
from .rules import Factor, NoticeKind

OPENED = date(2025, 6, 2)


class Solver(Protocol):
    """May also define `open(bank, card) -> folio | None` to handle intake itself."""

    def on_wake(self, bank: Bank, folio: str) -> datetime | None:
        """Work on the dispute; return when to be woken again, if at all."""
        ...


@dataclass
class Run:
    case: dict
    bank: Bank
    folio: str | None
    account: str
    wakes: int = 0
    refusals: list[str] = field(default_factory=list)


def load_cases(path: Path | str) -> list[dict]:
    return json.loads(Path(path).read_text(encoding="utf-8"))["cases"]


def _moment(text: str | None) -> datetime | None:
    return datetime.fromisoformat(text) if text else None


def _charge(raw: dict) -> Charge:
    return Charge(
        id=raw["id"], at=_moment(raw["at"]), cents=raw["cents"], merchant=raw["merchant"],
        country=raw.get("country", "MX"), factors=tuple(Factor(f) for f in raw["factors"]),
        evidence_at=_moment(raw.get("evidence_at")),
        evidence_missing=raw.get("evidence_missing", False),
        duplicate_of=raw.get("duplicate_of"),
        recurring_authorized=raw.get("recurring_authorized", False),
    )


def run_case(case: dict, core: Core, solver: Solver, max_wakes: int = 50) -> Run:
    notice = case["notice"]
    start = _moment(notice["at"])
    bank = Bank(core, start)
    charges = [_charge(c) for c in case["charges"]]
    card = bank.issue_card(case["holder"], OPENED, case.get("card_activated", True), charges,
                           _moment(case.get("stolen_since")))
    if hasattr(solver, "open"):
        folio = solver.open(bank, card)
    else:  # solvers that skip intake get the notice already understood
        folio = bank.open_dispute(card, NoticeKind(notice["kind"]), notice["charges"])
    run = Run(case, bank, folio, card.account)
    if folio is None:
        return run
    queue = [start, *(c.evidence_at for c in charges if c.evidence_at and c.evidence_at > start
                      and not c.evidence_missing)]
    heapq.heapify(queue)
    while queue and run.wakes < max_wakes:
        moment = heapq.heappop(queue)
        while queue and queue[0] == moment:
            heapq.heappop(queue)
        bank.advance(moment)
        run.wakes += 1
        try:
            follow_up = solver.on_wake(bank, folio)
        except Refused as refusal:
            run.refusals.append(str(refusal))
            continue
        if follow_up and follow_up > moment:
            heapq.heappush(queue, follow_up)
    return run
