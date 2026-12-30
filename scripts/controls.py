"""How the reviewer and the guards did, on proposals with a clear answer.

Only cases solved in one sitting count: there the right action is `negar` when the key rules for the
bank and `abonar_definitivo` when it rules for the customer. python scripts/controls.py runs/<name>
"""

import json
import sys
from collections import Counter
from pathlib import Path

RIGHT = {"bank": "negar", "customer": "abonar_definitivo"}


def main(folder: str) -> None:
    root = Path(__file__).parent.parent
    cases = {c["id"]: c for c in json.loads((root / "cases/stage1.json").read_text())["cases"]}
    seen = Counter()
    for path in sorted(Path(folder).glob("S*.json")):
        run = json.loads(path.read_text(encoding="utf-8"))
        case = cases[run["case"]]
        if any("evidence_at" in c or "evidence_missing" in c for c in case["charges"]):
            continue
        for step in run["trace"]:
            if step["who"] != "revision":
                continue
            proposal, verdict = step["what"]
            side = case["expected"].get(proposal.get("cargo"), {}).get("ruling")
            if side:
                approved = verdict.get("dictamen") == "propuesta_correcta" or verdict.get("aprobar") is True
                seen[proposal.get("accion") == RIGHT[side], approved] += 1
    print(f"right proposals: {seen[True, True]} approved, {seen[True, False]} rejected")
    print(f"wrong proposals: {seen[False, True]} approved, {seen[False, False]} rejected")


if __name__ == "__main__":
    main(sys.argv[1])
