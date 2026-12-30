# The agent team

```
customer (simulated) ⇄ intake ─► investigation ─► ruling ⇄ review
                          │            │             │
                       MCP server   MCP server    MCP server
                          └────────────┴─────────────┘
                               Bank: guards and audit log
```

| Agent | Job | Tools it can see |
| --- | --- | --- |
| Intake | Works out which charges the customer means and opens the dispute | `listar_cargos`, `abrir_aclaracion` |
| Investigation | Collects the facts, without recommending anything | `consultar_cargo`, `consultar_autenticacion` |
| Ruling | Applies the policy and proposes one action per charge | `consultar_plazos`, `resolver` |
| Review | Checks every proposal against the file before it runs | Its own form only |

- Prompts, policy and conversations are in Spanish, like the bank's customers.
- The policy the agents read is a versioned file, `compuerta/policies/aclaraciones_v1.md`. Stage 3 will
  change it on purpose.
- Dates and amounts are computed in code and handed to the agents. The verdict is theirs.
- The agents never see the output of `rules.assess`. A guard refusal does tell them why it refused.
- After three rejected proposals the charge goes to a person.
- On later wakes the agents start from the bank's file, not from memory of the first conversation.

Customers have four styles: clear, confused, terse and angry. The first line is scripted from the case,
and later replies come from the same model as the agents.

## Pilot runs

A pilot runs all 50 cases on GitHub's free CPU runners with an open model, so it costs nothing. Change
`pilots/current.json` to launch one, then `pilots/collect.json` to save its records under `runs/`.
Every record keeps the grade, the tokens of each call and the full transcript.

```bash
python scripts/report.py runs/qwen3.5-4b-v1
```
