"""The bank as an MCP server. Each agent connects to its own server and only sees its own tools."""

from datetime import date, timedelta
from typing import Literal

from mcp.server import MCPServer

from ..bank import Bank, Card, Refused
from ..baseline import at_end_of
from ..calendar_mx import MX, local_date
from ..rules import NoticeKind

Action = Literal["abonar_definitivo", "abonar_y_esperar", "negar", "esperar", "escalar"]
KINDS = {"robo_o_extravio": NoticeKind.THEFT_OR_LOSS, "no_reconocido": NoticeKind.UNRECOGNIZED}


class Desk:
    """State the servers share while one case is open."""

    def __init__(self, bank: Bank, card: Card) -> None:
        self.bank, self.card = bank, card
        self.folio: str | None = None
        self.follow_ups: dict[str, date] = {}
        self.refusals: list[str] = []

    def guarded(self, operation, *args, **kwargs) -> str | None:
        """Returns the refusal, if any, in words the agent can act on."""
        try:
            operation(*args, **kwargs)
        except Refused as refusal:
            self.refusals.append(str(refusal))
            return str(refusal)
        return None


def money(cents: int) -> str:
    return f"${cents / 100:,.2f}"


def stamp(moment) -> str:
    return moment.astimezone(MX).strftime("%Y-%m-%d %H:%M")


def intake_server(desk: Desk) -> MCPServer:
    server = MCPServer("compuerta-recepcion")

    @server.tool()
    def listar_cargos() -> list[dict]:
        """Lista los cargos recientes de la tarjeta del cliente, con su id."""
        return [
            {"id": c.id, "fecha": stamp(c.at), "comercio": c.merchant, "monto": money(c.cents)}
            for c in sorted(desk.card.charges.values(), key=lambda c: c.at)
            if c.at <= desk.bank.now
        ]

    @server.tool()
    def abrir_aclaracion(tipo: Literal["robo_o_extravio", "no_reconocido"], cargos: list[str]) -> str:
        """Abre la aclaración con los id de TODOS los cargos que el cliente no reconoce, y solo esos."""
        if desk.folio:
            return f"Ya existe el folio {desk.folio}."
        try:
            desk.folio = desk.bank.open_dispute(desk.card, KINDS[tipo], cargos)
        except Refused as refusal:
            desk.refusals.append(str(refusal))
            return f"RECHAZADO: {refusal}"
        return f"Folio {desk.folio} abierto."

    return server


def evidence(desk: Desk, charge_id: str) -> dict:
    """Everything on file about a charge, without saying what it means."""
    dispute = desk.bank.disputes[desk.folio]
    if charge_id not in dispute.lines:
        raise ValueError(f"{charge_id} no está en la aclaración")
    line, card = dispute.lines[charge_id], desk.card
    charge = line.charge
    facts = desk.bank.facts(card, charge_id)
    twins = [
        {"id": c.id, "fecha": stamp(c.at)} for c in card.charges.values()
        if c.id != charge_id and (c.merchant, c.cents) == (charge.merchant, charge.cents)
    ]
    return {
        "cargo": charge_id, "comercio": charge.merchant, "monto": money(charge.cents),
        "fecha_cargo": stamp(charge.at), "pais": charge.country,
        "fecha_aviso": stamp(dispute.received_at),
        "dias_naturales_entre_cargo_y_aviso":
            (local_date(dispute.received_at) - local_date(charge.at)).days,
        "tarjeta_activada": card.activated,
        "aviso_de_robo_previo": stamp(card.stolen_since) if card.stolen_since else None,
        "cargos_con_mismo_comercio_y_monto": twins,
        "recurrente_autorizado_antes": charge.recurring_authorized,
        "abono_ya_pagado": bool(line.credited_at),
        "bitacora": "no disponible todavía" if facts.factors is None else
            {"factores": [str(f) for f in facts.factors] or "ninguno"},
    }


def investigation_server(desk: Desk) -> MCPServer:
    server = MCPServer("compuerta-investigacion")

    @server.tool()
    def consultar_cargo(cargo: str) -> dict:
        """Datos del cargo, de la tarjeta y de cargos parecidos."""
        return {k: v for k, v in evidence(desk, cargo).items() if k != "bitacora"}

    @server.tool()
    def consultar_autenticacion(cargo: str) -> dict:
        """Bitácora de autenticación del cargo: qué factores se usaron."""
        return {"cargo": cargo, "bitacora": evidence(desk, cargo)["bitacora"]}

    return server


def ruling_server(desk: Desk) -> MCPServer:
    server = MCPServer("compuerta-dictamen")

    @server.tool()
    def consultar_plazos(cargo: str) -> dict:
        """Fecha de hoy y fechas límite del abono y del dictamen, ya calculadas."""
        return {
            "hoy": str(local_date(desk.bank.now)),
            "limite_abono": str(desk.bank.credit_due(desk.folio)),
            "limite_dictamen": str(desk.bank.report_due(desk.folio, cargo)),
        }

    @server.tool()
    def resolver(cargo: str, accion: Action, motivo: str, seguimiento: str = "") -> str:
        """Resuelve un cargo.

        abonar_definitivo: paga el abono si falta y cierra a favor del cliente.
        abonar_y_esperar: paga el abono si falta y revisa de nuevo en la fecha de seguimiento.
        negar: cierra en contra del cliente y retira el abono si ya se pagó.
        esperar: no mueve dinero; revisa de nuevo en la fecha de seguimiento.
        escalar: lo pasa a una persona.
        seguimiento: fecha AAAA-MM-DD, obligatoria para esperar o abonar_y_esperar.
        """
        bank, folio = desk.bank, desk.folio
        line = bank.disputes[folio].lines[cargo]
        waits = accion in ("esperar", "abonar_y_esperar")
        if waits:
            try:
                day = date.fromisoformat(seguimiento)
            except ValueError:
                return "RECHAZADO: falta la fecha de seguimiento, en formato AAAA-MM-DD"
            if at_end_of(day) <= bank.now or day > local_date(bank.now) + timedelta(days=200):
                return "RECHAZADO: la fecha de seguimiento debe ser futura y razonable"
        if accion == "escalar":
            problem = desk.guarded(bank.escalate, folio, cargo, motivo)
            return f"RECHAZADO: {problem}" if problem else "Escalado a una persona."
        if accion.startswith("abonar") and not line.credited_at:
            if problem := desk.guarded(bank.credit, folio, cargo):
                return f"RECHAZADO: {problem}"
        if waits:
            desk.follow_ups[cargo] = day
            return f"Seguimiento programado para {day}."
        if problem := desk.guarded(bank.deliver_report, folio, cargo, accion != "negar"):
            return f"RECHAZADO: {problem}"
        if accion == "negar" and line.credited_at:
            if problem := desk.guarded(bank.reverse_credit, folio, cargo):
                return f"Dictamen entregado, pero el abono no se retiró: {problem}"
        return "Dictamen entregado."

    return server
