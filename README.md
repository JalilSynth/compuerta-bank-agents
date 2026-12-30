# Compuerta

[![ci](https://github.com/JalilSynth/compuerta-bank-agents/actions/workflows/ci.yml/badge.svg)](https://github.com/JalilSynth/compuerta-bank-agents/actions/workflows/ci.yml)

**When a bank changes the model, the prompt or a rule behind an AI agent, which release gate catches
the damage, and how much does it cost before it does?**

Compuerta ("floodgate") is a simulated Mexican bank built to answer that. Agents resolve
unrecognized card charges under real Mexican deadlines, on top of a real open source core banking
system, [Apache Fineract](https://github.com/apache/fineract). All customers, merchants and charges
are synthetic.

## Status

Stage 1 of 4 is done. **There is no AI in the repo yet.** This stage builds the ground truth that the
agents will be measured against.

| Stage | What it adds | State |
| --- | --- | --- |
| 1. Foundations | Bank, legal rules in code, 50 cases with known answers, a solver without AI | Done |
| 2. Agents | Intake, investigation, ruling and review agents over MCP; simulated customers in Mexican Spanish | Next |
| 3. Gates | Offline tests, shadow mode, 5% canary, automatic rollback, planted failures | Planned |
| 4. Large run | Many cases, versions and repeats, with error margins | Planned |

## Stage 1 results

| Check | Result |
| --- | --- |
| Cases solved by the solver without AI, in-memory core | 50 of 50 |
| The same cases on Apache Fineract | 50 of 50 |
| Solvers and rules with one planted defect that the cases catch | 9 of 9 |

The first two rows show that the cases can be solved, not that the problem is easy for an agent: this
solver reads clean structured facts. Agents will have to get them out of a conversation.

## How it works

```
case file ──► simulator ──► solver (baseline today, agents next)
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

The compose file uses demo credentials and binds to localhost. Do not expose it.

## Limits

- The rules are our reading of the Mexican text, listed with sources in [docs/rules.md](docs/rules.md).
  This is not legal advice.
- Fineract has no credit card product, so a card line is a savings account with an overdraft.
- Cards, authentication logs and dispute files are our own simulation, not a vendor's system.
- The 50 cases were written by the same author as the rules. The answer key does not import the rule
  code, but it shares the same reading of the law.

MIT license.
