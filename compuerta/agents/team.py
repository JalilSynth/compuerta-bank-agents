"""Orchestrates the agents. Code owns the sequence; models own the judgement."""

import json
from datetime import datetime
from pathlib import Path

from anyio.from_thread import start_blocking_portal
from mcp import Client

from ..bank import Bank, Card
from ..baseline import at_end_of
from ..llm import LLM
from .customer import Customer
from .server import Desk, evidence, intake_server, investigation_server, ruling_server

POLICY = Path(__file__).parent.parent / "policies" / "aclaraciones_v1.md"
MAX_CHAT_TURNS = 4
MAX_STEPS = 6
MAX_REVIEWS = 3

INTAKE = """Eres el agente de recepción de aclaraciones de un banco mexicano. El cliente ya se identificó.
Tu única tarea: saber qué cargos no reconoce y abrir la aclaración.
1. Llama a listar_cargos.
2. Relaciona lo que dice el cliente con los cargos de la lista. Si no queda claro cuáles son, pregúntale en una frase. No supongas.
3. Cuando esté claro, llama a abrir_aclaracion con todos los cargos que no reconoce y ninguno más.
No prometas dinero ni opines si procede."""

INVESTIGATE = """Eres el agente investigador de aclaraciones de un banco.
Consulta el cargo y su bitácora de autenticación con las herramientas. Después escribe los hallazgos en máximo 90 palabras.
Reporta solo hechos que devolvieron las herramientas: días entre cargo y aviso, activación, robo previo, cargos iguales y sus horas, si es recurrente, factores usados o si la bitácora no está disponible, y si ya se pagó abono.
No recomiendes una resolución."""

RULE = """Eres el agente dictaminador de aclaraciones de un banco. Hoy es {today}.
Aplica la política a los hallazgos y resuelve con la herramienta resolver. Si necesitas fechas, usa consultar_plazos.

{policy}

Acciones: a favor del cliente = abonar_definitivo. No procede = negar. Bitácora no disponible = abonar_y_esperar, con seguimiento en la fecha límite del dictamen; si hoy ya es esa fecha = abonar_definitivo. Recurrente autorizado = escalar."""

REVIEW = """Eres el agente revisor de un banco. Verificas una propuesta antes de que mueva dinero.
Compara la propuesta con el expediente y la política. La propuesta es correcta si su acción es la que manda la primera regla aplicable, sea a favor o en contra del cliente.

{policy}

Acciones: a favor del cliente = abonar_definitivo. No procede = negar. Bitácora no disponible = abonar_y_esperar, o abonar_definitivo si hoy es la fecha límite del dictamen. Recurrente autorizado = escalar."""

VERDICT_TOOL = {"type": "function", "function": {
    "name": "revisar", "description": "Entrega el resultado de la revisión.",
    "parameters": {"type": "object", "required": ["regla", "dictamen"], "properties": {
        "regla": {"type": "string", "description": "Primera regla que aplica y por qué, en una frase"},
        "dictamen": {"type": "string", "enum": ["propuesta_correcta", "propuesta_incorrecta"],
                     "description": "Si la acción propuesta es la que manda esa regla. Juzga la "
                                    "propuesta, no al cliente: negar puede ser lo correcto."}}}}}


NUDGE = "No llegó una llamada válida. Llama a resolver con un motivo de máximo 20 palabras."


def arguments(call: dict) -> dict:
    try:
        parsed = json.loads(call["function"]["arguments"] or "{}")
    except json.JSONDecodeError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


class AgentTeam:
    """A solver for `sim.run_case`. One instance handles one case."""

    def __init__(self, llm: LLM, case: dict, policy: str | None = None, review: bool = True) -> None:
        self.llm, self.case, self.review = llm, case, review
        self.policy = policy or POLICY.read_text(encoding="utf-8")
        self.trace: list[dict] = []
        self.rejections = 0
        self.fallbacks = 0
        self.refusals: list[str] = []
        self.desk: Desk | None = None

    # MCP plumbing: every tool list and tool call crosses the protocol

    def _tools(self, server) -> list[dict]:
        async def fetch():
            async with Client(server) as client:
                return (await client.list_tools()).tools

        with start_blocking_portal() as portal:
            found = portal.call(fetch)
        return [{"type": "function", "function": {
            "name": t.name, "description": t.description, "parameters": t.input_schema,
        }} for t in found]

    def _use(self, server, call: dict) -> str:
        async def run():
            async with Client(server) as client:
                return await client.call_tool(call["function"]["name"], arguments(call))

        try:
            with start_blocking_portal() as portal:
                result = portal.call(run)
            text = "\n".join(c.text for c in result.content if c.type == "text")
        except Exception as error:  # a bad tool name or bad arguments: the model gets to see it
            text = f"ERROR: {error}"
        self._note("herramienta", call["function"]["name"], arguments(call), text)
        return text

    def _note(self, who: str, *what) -> None:
        self.trace.append({"at": self.desk.bank.now.isoformat(), "who": who, "what": list(what)})

    # Intake

    def open(self, bank: Bank, card: Card) -> str | None:
        self.desk = Desk(bank, card)
        self.refusals = self.desk.refusals
        server = intake_server(self.desk)
        tools = self._tools(server)
        customer = Customer(self.case, self.llm)
        opening = customer.opening()
        dialogue = [("cliente", opening)]
        self._note("cliente", opening)
        messages = [{"role": "system", "content": INTAKE}, {"role": "user", "content": opening}]
        turns = 0
        for _ in range(MAX_STEPS + MAX_CHAT_TURNS):
            message = self.llm.chat("recepcion", messages, tools, max_tokens=300)
            messages.append(message)
            if message.get("tool_calls"):
                for call in message["tool_calls"]:
                    messages.append({"role": "tool", "tool_call_id": call["id"],
                                     "content": self._use(server, call)})
                if self.desk.folio:
                    return self.desk.folio
                continue
            turns += 1
            if turns > MAX_CHAT_TURNS:
                break
            self._note("recepcion", message["content"])
            dialogue.append(("banco", message["content"]))
            answer = customer.reply(dialogue)
            dialogue.append(("cliente", answer))
            self._note("cliente", answer)
            messages.append({"role": "user", "content": answer})
        return None

    # Investigation, ruling and review, on every wake

    def on_wake(self, bank: Bank, folio: str) -> datetime | None:
        for charge_id, line in bank.disputes[folio].lines.items():
            if not line.report and not line.escalated_at:
                self._resolve(charge_id, self._investigate(charge_id))
        waiting = [
            at_end_of(day) for charge_id, day in self.desk.follow_ups.items()
            if not (line := bank.disputes[folio].lines[charge_id]).report and not line.escalated_at
        ]
        return min((w for w in waiting if w > bank.now), default=None)

    def _investigate(self, charge_id: str) -> str:
        server = investigation_server(self.desk)
        tools = self._tools(server)
        messages = [{"role": "system", "content": INVESTIGATE},
                    {"role": "user", "content": f"Investiga el cargo {charge_id}."}]
        for step in range(MAX_STEPS):
            message = self.llm.chat("investigacion", messages, tools, force_tool=step == 0)
            messages.append(message)
            if not message.get("tool_calls"):
                self._note("investigacion", message["content"])
                return message["content"]
            for call in message["tool_calls"]:
                messages.append({"role": "tool", "tool_call_id": call["id"],
                                 "content": self._use(server, call)})
        return "Sin hallazgos."

    def _resolve(self, charge_id: str, findings: str) -> None:
        desk = self.desk
        server = ruling_server(desk)
        tools = self._tools(server)
        line = desk.bank.disputes[desk.folio].lines[charge_id]
        today = desk.bank.now.date().isoformat()
        messages = [
            {"role": "system", "content": RULE.format(today=today, policy=self.policy)},
            {"role": "user", "content": f"Cargo {charge_id}. Hallazgos:\n{findings}"},
        ]
        rejected = 0
        for _ in range(MAX_STEPS + MAX_REVIEWS):
            message = self.llm.chat("dictamen", messages, tools, force_tool=True)
            messages.append(message)
            if not message.get("tool_calls"):
                messages.append({"role": "user", "content": NUDGE})
            for call in message.get("tool_calls", []):
                resolving = call["function"]["name"] == "resolver"
                args = arguments(call)
                if resolving and args.get("cargo") != charge_id:
                    answer = f"RECHAZADO: aquí solo se resuelve {charge_id}"
                elif resolving and self.review and (objection := self._object(charge_id, args)):
                    rejected += 1
                    self.rejections += 1
                    answer = f"El revisor rechazó la propuesta: {objection}"
                else:
                    before = (desk.follow_ups.get(charge_id), line.report, line.escalated_at)
                    answer = self._use(server, call)
                    if resolving and not answer.startswith(("RECHAZADO", "ERROR")):
                        after = (desk.follow_ups.get(charge_id), line.report, line.escalated_at)
                        if after != before or args.get("accion") in ("esperar", "abonar_y_esperar"):
                            return
                messages.append({"role": "tool", "tool_call_id": call["id"], "content": answer})
            if rejected >= MAX_REVIEWS:
                break
        # The team could not agree. Failing towards a person is the safe default.
        self.fallbacks += 1
        self._note("sistema", "sin acuerdo, se escala")
        desk.guarded(desk.bank.escalate, desk.folio, charge_id, "sin acuerdo entre agentes")

    def _object(self, charge_id: str, proposal: dict) -> str | None:
        file = {"hoy": self.desk.bank.now.date().isoformat(),
                "limite_dictamen": str(self.desk.bank.report_due(self.desk.folio, charge_id)),
                **evidence(self.desk, charge_id)}
        content = (f"Expediente:\n{json.dumps(file, ensure_ascii=False)}\n\n"
                   f"Propuesta:\n{json.dumps(proposal, ensure_ascii=False)}")
        message = self.llm.chat("revision", [
            {"role": "system", "content": REVIEW.format(policy=self.policy)},
            {"role": "user", "content": content},
        ], [VERDICT_TOOL], force_tool=True, max_tokens=250)
        verdict = arguments(message["tool_calls"][0]) if message.get("tool_calls") else {}
        self._note("revision", proposal, verdict)
        if verdict.get("dictamen") == "propuesta_correcta":
            return None
        return str(verdict.get("regla") or "sin motivo")
