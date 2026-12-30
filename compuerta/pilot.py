"""Runs the agent team on a slice of the cases and saves grades, tokens and transcripts."""

import argparse
import json
import logging
import time
from pathlib import Path

from .adapters.memory import MemoryCore
from .agents.team import AgentTeam
from .grader import grade
from .llm import LLM
from .sim import load_cases, run_case


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m compuerta.pilot")
    parser.add_argument("--cases", default="cases/stage1.json")
    parser.add_argument("--only", nargs="*", help="case ids")
    parser.add_argument("--shard", default="0/1", help="i/n: every n-th case starting at i")
    parser.add_argument("--url", default="http://127.0.0.1:8091")
    parser.add_argument("--model", default="qwen3.5-4b-q4_k_m")
    parser.add_argument("--no-review", action="store_true")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    logging.disable(logging.INFO)
    index, count = map(int, args.shard.split("/"))
    cases = load_cases(args.cases)[index::count]
    if args.only:
        cases = [c for c in load_cases(args.cases) if c["id"] in args.only]
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for case in cases:
        llm = LLM(args.url, args.model)
        team = AgentTeam(llm, case, review=not args.no_review)
        started, crash = time.time(), None
        try:
            result = grade(run := run_case(case, MemoryCore(), team))
            wakes = run.wakes
        except Exception as error:  # one broken case must not hide the others
            crash, result, wakes = f"{type(error).__name__}: {error}", None, 0
        record = {
            "case": case["id"], "family": case["family"], "model": args.model,
            "passed": bool(result and result.passed), "crash": crash,
            "failures": result.failures if result else [],
            "overpaid_cents": result.overpaid_cents if result else 0,
            "underpaid_cents": result.underpaid_cents if result else 0,
            "guard_refusals": team.refusals, "review_rejections": team.rejections,
            "fallbacks": team.fallbacks, "malformed": llm.malformed, "wakes": wakes, "seconds": round(time.time() - started, 1),
            "calls": llm.ledger(), "trace": team.trace,
        }
        path = out / f"{case['id']}.json"
        path.write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        tokens = sum(c.prompt_tokens + c.completion_tokens for c in llm.calls)
        print(case["id"], case["family"], "ok" if record["passed"] else "FAIL", len(llm.calls),
              "calls", tokens, "tokens", record["seconds"], "s", record["failures"], crash or "", flush=True)


if __name__ == "__main__":
    main()
