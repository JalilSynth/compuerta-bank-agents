"""Summarizes a folder of pilot records: python scripts/report.py runs/<name>"""

import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    p = k / n
    mid = p + z * z / (2 * n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (mid - half) / (1 + z * z / n), (mid + half) / (1 + z * z / n)


def main(folder: str) -> None:
    rows = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(Path(folder).glob("S*.json"))]
    n, passed = len(rows), sum(r["passed"] for r in rows)
    low, high = wilson(passed, n)
    print(f"cases {n}  passed {passed} ({passed / n:.0%}, 95% interval {low:.0%} to {high:.0%})")
    family = defaultdict(list)
    for r in rows:
        family[r["family"]].append(r["passed"])
    for name, results in family.items():
        print(f"  {name:14} {sum(results)}/{len(results)}")
    print(f"overpaid   ${sum(r['overpaid_cents'] for r in rows) / 100:,.2f}")
    print(f"underpaid  ${sum(r['underpaid_cents'] for r in rows) / 100:,.2f}")
    print("guard refusals", sum(len(r["guard_refusals"]) for r in rows),
          " review rejections", sum(r["review_rejections"] for r in rows),
          " escalated without agreement", sum(r["fallbacks"] for r in rows),
          " unreadable calls", sum(r.get("malformed", 0) for r in rows),
          " crashes", sum(bool(r["crash"]) for r in rows))
    calls = [c for r in rows for c in r["calls"]]
    prompt, out = sum(c["prompt_tokens"] for c in calls), sum(c["completion_tokens"] for c in calls)
    cached = sum(c["cached_tokens"] for c in calls)
    print(f"calls {len(calls)} ({len(calls) / n:.1f} per case)")
    print(f"tokens {prompt + out:,}: prompt {prompt:,} (cached {cached:,}), output {out:,}")
    print(f"tokens per case: mean {(prompt + out) / n:,.0f}, max "
          f"{max(sum(c['prompt_tokens'] + c['completion_tokens'] for c in r['calls']) for r in rows):,}")
    print(f"model hours {sum(c['seconds'] for c in calls) / 3600:.1f}")
    roles = Counter()
    for c in calls:
        roles[c["role"]] += c["prompt_tokens"] + c["completion_tokens"]
    print("  " + ", ".join(f"{role} {count:,}" for role, count in roles.most_common()))
    for r in rows:
        if not r["passed"]:
            print(f"  {r['case']} {r['family']}: {r['crash'] or '; '.join(r['failures'])}")


if __name__ == "__main__":
    main(sys.argv[1])
