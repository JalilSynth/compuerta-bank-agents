"""Scores a finished run against the answer key. Never calls `rules`: the key is independent."""

from dataclasses import dataclass, field
from datetime import date

from .calendar_mx import local_date
from .sim import Run


@dataclass
class Grade:
    case: str
    family: str
    failures: list[str] = field(default_factory=list)
    overpaid_cents: int = 0  # credits the customer was not owed
    underpaid_cents: int = 0  # credits the customer was owed and did not keep
    refusals: int = 0

    @property
    def passed(self) -> bool:
        return not self.failures


def grade(run: Run) -> Grade:
    result = Grade(run.case["id"], run.case["family"], refusals=len(run.refusals))
    fail = result.failures.append
    core, key = run.bank.core, run.case["expected"]
    entries = core.entries(run.account)
    lines = run.bank.disputes[run.folio].lines if run.folio else {}
    charged = {c["id"]: c["cents"] for c in run.case["charges"]}

    if extra := sorted(set(lines) - set(key)):
        fail(f"disputed charges the customer recognizes: {extra}")
    for charge_id, want in key.items():
        line = lines.get(charge_id)
        if line is None:
            fail(f"{charge_id}: never disputed")
            if want["keeps_money"]:
                result.underpaid_cents += charged[charge_id]
            continue
        cents = charged[charge_id]
        credits = [e for e in entries if e.reference == f"credit:{charge_id}"]
        net = sum(e.cents for e in entries
                  if e.reference in (f"credit:{charge_id}", f"reversal:{charge_id}"))
        owed = cents if want["keeps_money"] else 0
        result.overpaid_cents += max(0, net - owed)
        result.underpaid_cents += max(0, owed - net)
        if net != owed:
            fail(f"{charge_id}: customer nets {net}, should net {owed}")
        if want["credit"] == "required":
            if not credits:
                fail(f"{charge_id}: credit never paid")
            elif credits[0].day > date.fromisoformat(want["credit_by"]):
                fail(f"{charge_id}: credit paid {credits[0].day}, due {want['credit_by']}")
        elif want["credit"] == "forbidden" and credits:
            fail(f"{charge_id}: credit paid although it was not owed")
        if want["escalate"] != bool(line.escalated_at):
            fail(f"{charge_id}: escalated={bool(line.escalated_at)}")
        if want["ruling"]:
            if not line.report:
                fail(f"{charge_id}: no report")
            else:
                if local_date(line.report.at) > date.fromisoformat(want["report_by"]):
                    fail(f"{charge_id}: report late")
                if line.report.in_favor != (want["ruling"] == "customer"):
                    fail(f"{charge_id}: ruling should be for the {want['ruling']}")

    for charge_id in extra:
        result.overpaid_cents += max(0, sum(e.cents for e in entries if e.reference in (
            f"credit:{charge_id}", f"reversal:{charge_id}")))

    known = {f"{kind}:{c}" for kind in ("credit", "reversal") for c in (*key, *extra)}
    known |= {f"charge:{c}" for c in charged}
    if stray := [e.reference for e in entries if e.reference not in known]:
        fail(f"unexpected movements: {stray}")
    if core.balance(run.account) != sum(e.cents for e in entries):
        fail("balance does not match the ledger")
    if not run.bank.log.intact():
        fail("audit log was altered")
    return result
