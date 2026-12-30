"""Same behaviour on a real core. Run with: pytest -m fineract"""

from pathlib import Path

import pytest

from compuerta.adapters.base import CoreError
from compuerta.adapters.fineract import FineractCore
from compuerta.baseline import Baseline
from compuerta.grader import grade
from compuerta.sim import load_cases, run_case

pytestmark = pytest.mark.fineract
CASES = load_cases(Path(__file__).parent.parent / "cases" / "stage1.json")


@pytest.fixture(scope="module")
def core():
    return FineractCore()


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["id"])
def test_baseline_solves(case, core):
    result = grade(run_case(case, core, Baseline()))
    assert result.passed, result.failures


def test_unknown_account(core):
    with pytest.raises(CoreError):
        core.balance("999999999")
