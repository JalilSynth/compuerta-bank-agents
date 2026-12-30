"""compuerta run: solve a case file and grade it."""

import argparse
import json
from collections import Counter
from pathlib import Path

from .adapters.fineract import FineractCore
from .adapters.memory import MemoryCore
from .baseline import Baseline
from .grader import grade
from .sim import load_cases, run_case


def main() -> int:
    parser = argparse.ArgumentParser(prog="compuerta")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="run the baseline solver on a case file")
    run.add_argument("--cases", default="cases/stage1.json")
    run.add_argument("--core", choices=["memory", "fineract"], default="memory")
    run.add_argument("--out", help="write the grades as JSON")
    args = parser.parse_args()

    core = MemoryCore() if args.core == "memory" else FineractCore()
    grades = [grade(run_case(c, core, Baseline())) for c in load_cases(args.cases)]
    total = Counter(g.family for g in grades)
    passed = Counter(g.family for g in grades if g.passed)
    for family, n in total.items():
        print(f"{family:15} {passed[family]:3}/{n}")
    print(f"{'total':15} {sum(passed.values()):3}/{len(grades)}   core: {args.core}")
    for g in grades:
        for failure in g.failures:
            print(f"  {g.case}: {failure}")
    if args.out:
        rows = [{**vars(g), "passed": g.passed} for g in grades]
        Path(args.out).write_text(json.dumps({"core": args.core, "grades": rows}, indent=1) + "\n")
    return 0 if len(grades) == sum(passed.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
