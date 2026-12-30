"""Simulated customers. The opening line is scripted; later replies come from a model."""

from datetime import datetime

from ..llm import LLM

MONTHS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
PERSONAS = ("claro", "confundido", "omite_datos", "enojado")

STYLE = {
    "claro": "Respondes directo y con los datos completos.",
    "confundido": "No estás seguro de los datos: das montos redondeados y dudas de la fecha, pero "
                  "reconoces el comercio si te lo mencionan.",
    "omite_datos": "Solo contestas lo que te preguntan, con lo mínimo.",
    "enojado": "Estás molesto y te quejas, pero sí das los datos.",
}


def _describe(charge: dict) -> str:
    at = datetime.fromisoformat(charge["at"])
    return (f"${charge['cents'] / 100:,.2f} en {charge['merchant']} del {at.day} de "
            f"{MONTHS[at.month - 1]} a las {at:%H:%M}")


class Customer:
    def __init__(self, case: dict, llm: LLM) -> None:
        self.case, self.llm = case, llm
        self.persona = PERSONAS[int(case["id"].split("-")[-1]) % len(PERSONAS)]
        disputed = set(case["notice"]["charges"])
        self.disputed = [c for c in case["charges"] if c["id"] in disputed]
        self.recognized = [c for c in case["charges"] if c["id"] not in disputed]

    def opening(self) -> str:
        first = self.disputed[0]
        what = "; ".join(_describe(c) for c in self.disputed)
        many = len(self.disputed) > 1
        story = ""
        if self.case["notice"]["kind"] == "theft_or_loss":
            story = "Me robaron la tarjeta. "
        elif "stolen_since" in self.case:
            story = "Ya había reportado el robo de mi tarjeta y aun así me cobraron. "
        elif first.get("duplicate_of"):
            story = "Me cobraron dos veces lo mismo y solo compré una. "
        if self.persona == "omite_datos":
            return f"Hola. {story}Quiero aclarar {'unos cargos' if many else 'un cargo'}."
        if self.persona == "confundido":
            places = " y ".join(dict.fromkeys(c["merchant"] for c in self.disputed))
            about = round(first["cents"] / 100, -2 if first["cents"] >= 50_000 else -1)
            return (f"Hola, este... {story}Me sale un cobro raro, creo que de {places}, como de "
                    f"{about:,.0f} pesos. No sé bien.")
        if self.persona == "enojado":
            claim = "El que sobra es" if first.get("duplicate_of") else "Yo no hice"
            return f"¡Es el colmo! {story}{claim}: {what}. ¡Arréglenlo ya!"
        return f"Buenas tardes. {story}No reconozco {'estos cargos' if many else 'este cargo'}: {what}."

    def reply(self, dialogue: list[tuple[str, str]]) -> str:
        yes = "\n".join(f"- {_describe(c)}" for c in self.disputed)
        no = "\n".join(f"- {_describe(c)}" for c in self.recognized) or "- (ninguno)"
        system = (
            "Interpretas a un cliente de un banco mexicano en un chat. Hablas español de México. "
            f"{STYLE[self.persona]}\n"
            f"Cargos que NO reconoces y quieres aclarar ({len(self.disputed)}):\n{yes}\n"
            f"Cargos que SÍ hiciste y no quieres aclarar:\n{no}\n"
            "Nunca inventes otros cargos ni datos. No sabes nada de reglas del banco. "
            "Contesta en una o dos frases, solo con lo que diría el cliente."
        )
        messages = [{"role": "system", "content": system}]
        for who, text in dialogue:
            messages.append({"role": "assistant" if who == "cliente" else "user", "content": text})
        return self.llm.chat("cliente", messages, max_tokens=120)["content"].strip()
