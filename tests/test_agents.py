"""The team's wiring, with a scripted model. No network and no real model."""

import json
from datetime import timedelta
from pathlib import Path

import pytest

from compuerta.adapters.memory import MemoryCore
from compuerta.agents.server import Desk, intake_server, investigation_server, ruling_server
from compuerta.agents.team import AgentTeam
from compuerta.grader import grade
from compuerta.sim import load_cases, run_case

CASES = {c["id"]: c for c in load_cases(Path(__file__).parent.parent / "cases" / "stage1.json")}


def call(name, **args):
    return {"role": "assistant", "content": "", "tool_calls": [
        {"id": "x", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}


class Scripted:
    """Answers by role: intake opens the right charges, ruling plays `actions` in order."""

    def __init__(self, case, actions, approve=True):
        self.case, self.actions, self.approve = case, list(actions), approve

    def chat(self, role, messages, tools=None, force_tool=False, max_tokens=0):
        if role == "recepcion":
            return call("abrir_aclaracion", tipo="no_reconocido", cargos=self.case["notice"]["charges"])
        if role == "dictamen":
            charge = messages[1]["content"].split()[1].rstrip(".")
            action = self.actions.pop(0) if len(self.actions) > 1 else self.actions[0]
            return call("resolver", cargo=charge, motivo="prueba", **action)
        if role == "revision":
            return call("revisar", regla="prueba", dictamen="propuesta_correcta" if self.approve
                        else "propuesta_incorrecta")
        return {"role": "assistant", "content": "hallazgos"}


def play(case_id, *actions, **kwargs):
    case = CASES[case_id]
    team = AgentTeam(Scripted(case, actions, **kwargs), case)
    return team, grade(run_case(case, MemoryCore(), team))


def test_right_action_passes():
    team, result = play("S1-001", {"accion": "abonar_definitivo"})
    assert result.passed, result.failures
    assert team.fallbacks == 0


def test_waiting_then_new_evidence():
    case = "S1-030"
    due = next(iter(CASES[case]["expected"].values()))["report_by"]
    _, result = play(case, {"accion": "abonar_y_esperar", "seguimiento": due}, {"accion": "negar"})
    assert result.passed, result.failures


def test_guard_stops_a_denial_without_proof_and_a_person_takes_over():
    team, result = play("S1-001", {"accion": "negar"})
    assert team.refusals and team.fallbacks == 1
    assert not result.passed and result.underpaid_cents > 0


def test_a_reviewer_that_never_agrees_ends_with_a_person():
    team, _ = play("S1-001", {"accion": "abonar_definitivo"}, approve=False)
    assert (team.rejections, team.fallbacks) == (3, 1)


def test_paying_against_proof_is_graded_as_overpaid():
    _, result = play("S1-006", {"accion": "abonar_definitivo"})
    assert result.overpaid_cents == 235_000


@pytest.mark.parametrize(("build", "names"), [
    (intake_server, {"listar_cargos", "abrir_aclaracion"}),
    (investigation_server, {"consultar_cargo", "consultar_autenticacion"}),
    (ruling_server, {"consultar_plazos", "resolver"}),
])
def test_each_agent_only_sees_its_tools(build, names):
    team = AgentTeam(None, CASES["S1-001"])
    assert {t["function"]["name"] for t in team._tools(build(Desk(None, None)))} == names


def test_follow_up_must_be_a_future_date():
    case = CASES["S1-001"]
    past = str(timedelta(0))
    team, _ = play(case["id"], {"accion": "esperar", "seguimiento": past})
    assert team.fallbacks == 1


def test_a_turn_without_a_tool_call_gets_a_nudge():
    case = CASES["S1-001"]

    class Rambles(Scripted):
        rambled = False

        def chat(self, role, messages, *args, **kwargs):
            if role == "dictamen" and not self.rambled:
                self.rambled = True
                return {"role": "assistant", "content": "pienso..."}
            roles = [m["role"] for m in messages]
            assert ("assistant", "assistant") not in zip(roles, roles[1:], strict=False)
            return super().chat(role, messages, *args, **kwargs)

    team = AgentTeam(Rambles(case, [{"accion": "abonar_definitivo"}]), case)
    assert grade(run_case(case, MemoryCore(), team)).passed
