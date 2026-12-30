# Compuerta

[![ci](https://github.com/JalilSynth/compuerta-bank-agents/actions/workflows/ci.yml/badge.svg)](https://github.com/JalilSynth/compuerta-bank-agents/actions/workflows/ci.yml)

**When a bank changes the model, the prompt or a rule behind an AI agent, which release gate catches
the damage, and how much does it cost before it does?**

Compuerta ("floodgate") is a simulated Mexican bank built to answer that. Agents resolve
unrecognized card charges under real Mexican deadlines, on top of a real open source core banking
system, [Apache Fineract](https://github.com/apache/fineract). All customers, merchants and charges
are synthetic.

## Status

Stages 1 and 2 of 4 are done. **The release gates do not exist yet.** What exists is the bank, the
answer key and a first team of agents, which is far from good enough for a real bank.

| Stage | What it adds | State |
| --- | --- | --- |
| 1. Foundations | Bank, legal rules in code, 50 cases with known answers, a solver without AI | Done |
| 2. Agents | Intake, investigation, ruling and review agents over MCP; simulated customers in Mexican Spanish | Done |
| 3. Gates | Offline tests, shadow mode, 5% canary, automatic rollback, planted failures | Next |
| 4. Large run | Many cases, versions and repeats, with error margins | Planned |

## Stage 1 results

| Check | Result |
| --- | --- |
| Cases solved by the solver without AI, in-memory core | 50 of 50 |
| The same cases on Apache Fineract | 50 of 50 |
| Solvers and rules with one planted defect that the cases catch | 9 of 9 |

The first two rows show that the cases can be solved, not that the problem is easy for an agent: this
solver reads clean structured facts. Agents will have to get them out of a conversation.

## Stage 2 results

Four agents and the simulated customer, all on Qwen3.5 4B (Q4_K_M) on free CPU runners. One run per
case, in-memory core.

| | Pilot 1 | Pilot 2 |
| --- | --- | --- |
| Cases fully right | 21 of 50 | 31 of 50 |
| 95% interval | 29% to 56% | 48% to 74% |
| Crashes | 12 | 0 |
| Paid in excess / left unpaid | $27,150 / $7,920 | $22,869 / $25,049 |
| Tokens per case | 12,613 | 13,398 |

- **Pilot 1 had two bugs of ours.** Truncated replies crashed the harness, and the review form was
  ambiguous. Pilot 2 fixes both, so the difference measures our fixes, not a better model.
- **The reviewer agent is not a control.** In pilot 2, on cases solved in one sitting, it approved 34 of
  49 wrong proposals and rejected 16 of 40 right ones. Retries on the same charge count each time.
- **The guards in code did hold.** They refused 30 attempts, in 5 cases, to deny a customer without proof.
- **A frequent error is reading a rule backwards**: "the notice arrived within 90 days, so rule 3 does not
  apply" and then denying the claim under rule 3.

The transcripts are in `runs/`. How the team works: [docs/agents.md](docs/agents.md).

## How it works

```
case file ──► simulator ──► solver (baseline or agents)
                 │               │ asks and acts only through the bank
                 │               ▼
                 │            Bank: guards, legal rules, hash-chained audit log
                 │               │
                 │               ▼
                 │            core: Apache Fineract, or in memory for fast tests
                 ▼
              grader ◄── answer key, built without importing the rules
```

- **Guards live in code.** The amount of a credit comes from the ledger, a credit is paid once, and
  nobody can rule against a customer without proof or claw back a credit that became final.
- **Mistakes that guards cannot stop are graded.** Missing a deadline, or paying a credit although
  the bank held proof, is possible on purpose.
- **Time matters.** Evidence can arrive weeks later. The solver has to schedule its own follow-ups.

## Run it

```bash
uv venv && . .venv/bin/activate && uv pip install -e '.[dev]'
pytest -m "not fineract"      # seconds
compuerta run                 # 50 cases, in memory

docker compose -f infra/docker-compose.yml up -d   # Fineract takes about 90 s and 1.2 GB of RAM
compuerta run --core fineract
```

To run the agents, start any server with the OpenAI chat API and tool calls:

```bash
python scripts/fetch_model.py ai/qwen3.5 4b model.gguf   # from Docker Hub, no account needed
python -m compuerta.pilot --help
python scripts/report.py runs/qwen3.5-4b-v2
python scripts/controls.py runs/qwen3.5-4b-v2   # how the reviewer did
```

The compose file uses demo credentials and binds to localhost. Do not expose it.

## Limits

- The rules are our reading of the Mexican text, listed with sources in [docs/rules.md](docs/rules.md).
  This is not legal advice.
- Fineract has no credit card product, so a card line is a savings account with an overdraft.
- Cards, authentication logs and dispute files are our own simulation, not a vendor's system.
- The 50 cases were written by the same author as the rules. The answer key does not import the rule
  code, but it shares the same reading of the law.
- Pilot 2 was tuned on the same 50 cases it is scored on. The large run needs new cases.
- One small model plays every agent and the customer. Results say nothing about larger models.

MIT license.
