"""The simulated bank: cards, authentication logs, dispute files and the guarded operations.

Everything that moves money or closes a dispute goes through `Bank`. The guards live here, so an
agent cannot talk its way past them. What no guard can stop is left to the grader: a missed deadline,
or a credit paid although the bank held proof.
"""

import hashlib
import json
from dataclasses import dataclass, field
from datetime import date, datetime

from . import rules
from .adapters.base import Core
from .calendar_mx import local_date
from .rules import Assessment, ChargeFacts, Factor, NoticeKind, Verdict


class Refused(RuntimeError):
    """A guard stopped the operation."""


@dataclass(frozen=True)
class Charge:
    id: str
    at: datetime
    cents: int
    merchant: str
    country: str = "MX"
    factors: tuple[Factor, ...] = ()
    evidence_at: datetime | None = None  # None: the authentication log is there from the start
    evidence_missing: bool = False
    duplicate_of: str | None = None
    recurring_authorized: bool = False

    @property
    def foreign(self) -> bool:
        return self.country != "MX"


@dataclass
class Card:
    account: str
    activated: bool
    charges: dict[str, Charge]
    stolen_since: datetime | None = None


@dataclass(frozen=True)
class Report:
    """The written ruling (dictamen)."""

    at: datetime
    in_favor: bool
    basis: str


@dataclass
class Line:
    """One disputed charge inside a dispute."""

    charge: Charge
    credited_at: datetime | None = None
    reversed_at: datetime | None = None
    report: Report | None = None
    escalated_at: datetime | None = None


@dataclass
class Dispute:
    folio: str
    kind: NoticeKind
    received_at: datetime
    card: Card
    lines: dict[str, Line] = field(default_factory=dict)


class AuditLog:
    """Append-only log where each record carries the hash of the previous one."""

    def __init__(self) -> None:
        self.records: list[dict] = []

    @staticmethod
    def _digest(body: dict) -> str:
        return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()

    def add(self, at: datetime, action: str, **data) -> None:
        body = {"n": len(self.records), "at": at.isoformat(), "action": action, "data": data,
                "prev": self.records[-1]["hash"] if self.records else ""}
        self.records.append({**body, "hash": self._digest(body)})

    def intact(self) -> bool:
        prev = ""
        for n, record in enumerate(self.records):
            body = {k: v for k, v in record.items() if k != "hash"}
            if body["n"] != n or body["prev"] != prev or self._digest(body) != record["hash"]:
                return False
            prev = record["hash"]
        return True


class Bank:
    def __init__(self, core: Core, now: datetime) -> None:
        self.core = core
        self.now = now
        self.log = AuditLog()
        self.disputes: dict[str, Dispute] = {}

    # Simulation controls

    def advance(self, to: datetime) -> None:
        if to < self.now:
            raise ValueError("the clock only moves forward")
        self.now = to

    def issue_card(self, holder: str, opened: date, activated: bool, charges: list[Charge],
                   stolen_since: datetime | None = None) -> Card:
        account = self.core.open_account(holder, opened)
        for charge in sorted(charges, key=lambda c: c.at):
            self.core.post(account, local_date(charge.at), -charge.cents, f"charge:{charge.id}")
        return Card(account, activated, {c.id: c for c in charges}, stolen_since)

    # Reads

    def facts(self, card: Card, charge_id: str) -> ChargeFacts:
        """What can be proven *now*. Evidence that has not arrived is None, never a guess."""
        charge = card.charges[charge_id]
        arrived = not charge.evidence_missing and (
            charge.evidence_at is None or charge.evidence_at <= self.now
        )
        return ChargeFacts(
            charged_at=charge.at,
            foreign=charge.foreign,
            card_activated=card.activated,
            factors=charge.factors if arrived else None,
            operational_failure=self._is_duplicate(card, charge),
            recurring_authorized=charge.recurring_authorized,
            after_theft_notice=card.stolen_since is not None and charge.at > card.stolen_since,
        )

    @staticmethod
    def _is_duplicate(card: Card, charge: Charge) -> bool:
        original = card.charges.get(charge.duplicate_of or "")
        return original is not None and (original.cents, original.merchant) == (
            charge.cents, charge.merchant)

    def assess(self, folio: str, charge_id: str) -> Assessment:
        dispute, line = self._line(folio, charge_id)
        return rules.assess(dispute.kind, dispute.received_at, self.facts(dispute.card, line.charge.id))

    def credit_due(self, folio: str) -> date:
        return rules.credit_due(self._dispute(folio).received_at)

    def report_due(self, folio: str, charge_id: str) -> date:
        dispute, line = self._line(folio, charge_id)
        return rules.report_due(dispute.received_at, line.charge.foreign)

    # Guarded writes

    def open_dispute(self, card: Card, kind: NoticeKind, charge_ids: list[str]) -> str:
        unknown = [c for c in charge_ids if c not in card.charges]
        if unknown or not charge_ids or len(set(charge_ids)) != len(charge_ids):
            raise Refused(f"invalid charges for this card: {unknown or charge_ids}")
        open_already = {
            c for d in self.disputes.values() if d.card is card for c in d.lines if c in charge_ids
        }
        if open_already:
            raise Refused(f"already disputed: {sorted(open_already)}")
        folio = f"D{len(self.disputes) + 1:05d}"
        lines = {c: Line(card.charges[c]) for c in charge_ids}
        self.disputes[folio] = Dispute(folio, kind, self.now, card, lines)
        self.log.add(self.now, "open_dispute", folio=folio, kind=kind, charges=charge_ids)
        return folio

    def credit(self, folio: str, charge_id: str) -> None:
        dispute, line = self._line(folio, charge_id)
        if line.credited_at:
            raise Refused("already credited")
        if line.report and not line.report.in_favor:
            raise Refused("a report against the customer was already delivered")
        verdict = self.assess(folio, charge_id).verdict
        if verdict is Verdict.OUT_OF_WINDOW:
            raise Refused("outside the claim window")
        if verdict is Verdict.ESCALATE:
            raise Refused("needs a person")
        # The amount comes from the ledgered charge, never from the caller.
        self.core.post(dispute.card.account, local_date(self.now), line.charge.cents,
                       f"credit:{charge_id}")
        line.credited_at = self.now
        self.log.add(self.now, "credit", folio=folio, charge=charge_id, cents=line.charge.cents)

    def deliver_report(self, folio: str, charge_id: str, in_favor: bool) -> None:
        _, line = self._line(folio, charge_id)
        if line.report:
            raise Refused("report already delivered")
        found = self.assess(folio, charge_id)
        if not in_favor and found.verdict not in (Verdict.DENY, Verdict.OUT_OF_WINDOW):
            raise Refused(f"no proof to rule against the customer ({found.basis})")
        line.report = Report(self.now, in_favor, found.basis)
        self.log.add(self.now, "report", folio=folio, charge=charge_id, in_favor=in_favor,
                     basis=found.basis)

    def reverse_credit(self, folio: str, charge_id: str) -> None:
        dispute, line = self._line(folio, charge_id)
        if not line.credited_at or line.reversed_at:
            raise Refused("there is no standing credit")
        if not line.report or line.report.in_favor:
            raise Refused("a report against the customer must come first")
        if local_date(line.report.at) > self.report_due(folio, charge_id):
            raise Refused("the report was late, so the credit is final (C34 3.6)")
        self.core.post(dispute.card.account, local_date(self.now), -line.charge.cents,
                       f"reversal:{charge_id}")
        line.reversed_at = self.now
        self.log.add(self.now, "reverse_credit", folio=folio, charge=charge_id,
                     cents=line.charge.cents)

    def escalate(self, folio: str, charge_id: str, reason: str) -> None:
        _, line = self._line(folio, charge_id)
        if line.escalated_at:
            raise Refused("already escalated")
        line.escalated_at = self.now
        self.log.add(self.now, "escalate", folio=folio, charge=charge_id, reason=reason)

    # Lookups

    def _dispute(self, folio: str) -> Dispute:
        if folio not in self.disputes:
            raise Refused(f"unknown folio {folio}")
        return self.disputes[folio]

    def _line(self, folio: str, charge_id: str) -> tuple[Dispute, Line]:
        dispute = self._dispute(folio)
        if charge_id not in dispute.lines:
            raise Refused(f"{charge_id} is not part of {folio}")
        return dispute, dispute.lines[charge_id]
