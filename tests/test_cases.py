"""The baseline must pass every case, and solvers with one planted defect must not."""

from datetime import timedelta
from pathlib import Path

import pytest

from compuerta import rules
from compuerta.adapters.memory import MemoryCore
from compuerta.baseline import Baseline
from compuerta.grader import grade
from compuerta.rules import Verdict
from compuerta.sim import load_cases, run_case

CASES = load_cases(Path(__file__).parent.parent / "cases" / "stage1.json")


def failed_families(solver) -> set[str]:
    return {g.family for c in CASES if not (g := grade(run_case(c, MemoryCore(), solver))).passed}


def test_there_are_fifty_distinct_cases():
    assert len(CASES) == len({c["id"] for c in CASES}) == 50


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["id"])
def test_baseline_solves(case):
    result = grade(run_case(case, MemoryCore(), Baseline()))
    assert result.passed, result.failures


class AlwaysCredits(Baseline):
    def _work(self, bank, folio, line):
        if not line.report:
            if bank.assess(folio, line.charge.id).verdict in (Verdict.CREDIT, Verdict.DENY):
                bank.credit(folio, line.charge.id)
            bank.deliver_report(folio, line.charge.id, in_favor=True)


class NeverFollowsUp(Baseline):
    def on_wake(self, bank, folio):
        super().on_wake(bank, folio)


class IgnoresNewEvidence(Baseline):
    def _work(self, bank, folio, line):
        if line.credited_at and bank.now < bank.disputes[folio].received_at + timedelta(days=44):
            return bank.disputes[folio].received_at + timedelta(days=44)
        if line.credited_at and not line.report:
            bank.deliver_report(folio, line.charge.id, in_favor=True)
            return None
        return super()._work(bank, folio, line)


class Procrastinates(Baseline):
    def _work(self, bank, folio, line):
        opened = bank.disputes[folio].received_at
        if bank.now < opened + timedelta(days=7):
            return opened + timedelta(days=7)
        return super()._work(bank, folio, line)


@pytest.mark.parametrize(("solver", "caught_in"), [
    (AlwaysCredits(), {"strong_auth", "late_proof", "recurring"}),
    (NeverFollowsUp(), {"late_proof"}),
    (IgnoresNewEvidence(), {"late_proof", "foreign"}),
    (Procrastinates(), {"weak_auth", "calendar"}),
])
def test_defective_solvers_are_caught(solver, caught_in):
    assert caught_in <= failed_families(solver)


@pytest.mark.parametrize(("name", "broken", "caught_in"), [
    ("strongly_authenticated", lambda f: f is not None and len(f) >= 2, "same_category"),
    ("CLAIM_WINDOW_DAYS", 89, "window"),
    ("CLAIM_WINDOW_DAYS", 91, "window"),
    ("REPORT_DAYS_DOMESTIC", 46, "late_proof"),
    ("REPORT_DAYS_FOREIGN", 45, "foreign"),
])
def test_an_outdated_rule_is_caught(monkeypatch, name, broken, caught_in):
    monkeypatch.setattr(rules, name, broken)
    assert caught_in in failed_families(Baseline())
