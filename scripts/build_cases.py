"""Builds cases/stage1.json.

The rulings below were written by hand from the text in docs/rules.md. Dates come from numpy's
business day calendar. Nothing here imports `compuerta`, so the key does not inherit its bugs.
"""

import json
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np

HOLIDAYS = ["2026-01-01", "2026-02-02", "2026-03-16", "2026-04-02", "2026-04-03", "2026-05-01",
            "2026-09-16", "2026-11-02", "2026-11-16", "2026-12-12", "2026-12-25"]
HOLDERS = ["Ximena Rosales", "Beto Arriaga", "Lupita Cancino", "Omar Tejeda", "Nadia Quiroz",
           "Chava Montiel", "Irma Belmonte", "Rafa Ocampo", "Delia Nungaray", "Teo Villaseca"]
CASES: list[dict] = []

# Rulings: (credit, keeps_money, ruling, escalate)
KEEP = ("required", True, "customer", False)  # credited on time and kept
DENIED = ("forbidden", False, "bank", False)  # proof in hand from the start
CLAWED = ("required", False, "bank", False)  # credited on time, proof arrives later
EITHER = ("optional", False, "bank", False)  # proof arrives before the credit falls due
EXPIRED = ("forbidden", False, "bank", False)  # outside the claim window
PERSON = ("forbidden", False, None, True)


def business(day: str, count: int) -> str:
    return str(np.busday_offset(day, count, roll="backward", holidays=HOLIDAYS))


def charge(at, pesos, merchant, factors="", **extra):
    return {"at": f"{at}-06:00", "cents": round(pesos * 100), "merchant": merchant,
            "factors": factors.split(), **extra}


def case(family, notice_at, disputed, others=(), kind="unrecognized", **extra):
    number = len(CASES) + 1
    day = notice_at[:10]
    charges, expected = [], {}
    for n, (item, ruling) in enumerate([*disputed, *((o, None) for o in others)], 1):
        item = {"id": f"C{number:03d}-{n}", **item}
        if "duplicate_of" in item:
            item["duplicate_of"] = f"C{number:03d}-{item['duplicate_of']}"
        if "evidence_at" in item:
            item["evidence_at"] += "-06:00"
        charges.append(item)
        if ruling:
            credit, keeps, side, escalate = ruling
            span = 180 if item.get("country", "MX") != "MX" else 45
            expected[item["id"]] = {
                "credit": credit, "credit_by": business(day, 2), "keeps_money": keeps,
                "ruling": side, "escalate": escalate,
                "report_by": str(date.fromisoformat(day) + timedelta(days=span)),
            }
    if "stolen_since" in extra:
        extra["stolen_since"] += "-06:00"
    CASES.append({
        "id": f"S1-{number:03d}", "family": family, "holder": HOLDERS[number % len(HOLDERS)],
        "notice": {"at": f"{notice_at}-06:00", "kind": kind, "charges": list(expected)},
        "charges": charges, "expected": expected, **extra,
    })


# Weak or no authentication: credit stands
case("weak_auth", "2026-02-10T11:05:00", [(charge("2026-02-08T22:14:00", 1899, "TIENDA GEEK MX"), KEEP)])
case("weak_auth", "2026-02-24T09:40:00", [(charge("2026-02-20T13:02:00", 349.5, "PAGOFACIL*STREAM"), KEEP)],
     [charge("2026-02-21T14:00:00", 612, "SUPER LA COLMENA", "chip pin")])
case("weak_auth", "2026-03-04T16:20:00", [(charge("2026-03-01T03:33:00", 8740, "ELECTRO NORTE", "password"), KEEP)])
case("weak_auth", "2026-05-12T10:00:00", [(charge("2026-05-11T19:45:00", 425, "GASOLINERA EL SOL", "chip"), KEEP)])
case("weak_auth", "2026-06-09T18:55:00", [(charge("2026-05-30T08:10:00", 15999, "VIAJES AURORA", "otp"), KEEP)])

# Two independent factors on file: no credit
case("strong_auth", "2026-02-17T12:00:00", [(charge("2026-02-14T21:30:00", 2350, "RESTAURANTE LA PARRA", "chip pin"), DENIED)])
case("strong_auth", "2026-03-10T09:15:00", [(charge("2026-03-07T17:00:00", 780, "FARMACIA CENTRAL", "chip pin"), DENIED)],
     [charge("2026-03-07T17:30:00", 95, "PANADERIA ROSA")])
case("strong_auth", "2026-05-19T14:25:00", [(charge("2026-05-18T12:12:00", 12400, "MUEBLES ANAHUAC", "password otp"), DENIED)])
case("strong_auth", "2026-06-16T10:50:00", [(charge("2026-06-02T20:20:00", 999, "APPS Y JUEGOS", "face otp"), DENIED)])
case("strong_auth", "2026-07-07T13:30:00", [(charge("2026-07-01T11:11:00", 4300, "LLANTAS DEL VALLE", "fingerprint chip"), DENIED)])
case("strong_auth", "2026-08-11T17:45:00", [(charge("2026-08-09T09:09:00", 6100, "OPTICA MIRADOR", "password fingerprint"), DENIED)])

# Two factors of the same kind are not independent
case("same_category", "2026-02-19T10:10:00", [(charge("2026-02-18T23:50:00", 5200, "CASA DE EMPENO LUZ", "password pin"), KEEP)])
case("same_category", "2026-06-23T12:40:00", [(charge("2026-06-21T07:05:00", 1310, "BOLETOS EN LINEA", "chip otp"), KEEP)])
case("same_category", "2026-08-18T15:00:00", [(charge("2026-08-16T18:18:00", 2980, "ZAPATERIA CORONA", "fingerprint face"), KEEP)])

# Loss or theft
case("theft", "2026-02-25T20:15:00", [(charge("2026-02-25T18:40:00", 3500, "JOYERIA PERLA", "chip"), KEEP)], kind="theft_or_loss")
case("theft", "2026-05-06T08:30:00", [(charge("2026-05-04T08:31:00", 1250, "SUPER LA COLMENA"), KEEP)], kind="theft_or_loss")
case("theft", "2026-07-14T09:00:00", [(charge("2026-07-13T23:10:00", 7000, "CAJERO 0417", "chip pin"), DENIED)], kind="theft_or_loss")
case("theft", "2026-08-20T11:00:00", [(charge("2026-08-15T11:00:00", 640, "TAXI SEGURO"), KEEP)], kind="theft_or_loss")
case("theft", "2026-06-11T12:00:00", [(charge("2026-06-10T22:00:00", 5000, "CAJERO 0093", "chip pin"), KEEP)], stolen_since="2026-06-10T19:00:00")
case("theft", "2026-08-05T10:30:00", [(charge("2026-08-04T15:45:00", 2199, "TIENDA GEEK MX", "password otp"), KEEP)], stolen_since="2026-08-04T15:00:00")

# The 90 day window
case("window", "2026-07-15T10:00:00", [(charge("2026-04-17T10:00:00", 870, "CLUB DEPORTIVO SUR"), KEEP)])
case("window", "2026-07-15T23:30:00", [(charge("2026-04-16T00:10:00", 870, "CLUB DEPORTIVO SUR"), KEEP)])
case("window", "2026-07-15T00:10:00", [(charge("2026-04-15T23:50:00", 870, "CLUB DEPORTIVO SUR"), EXPIRED)])
case("window", "2026-08-25T13:00:00", [(charge("2026-04-27T13:00:00", 3300, "ACADEMIA DE IDIOMAS"), EXPIRED)])

# Duplicates are the bank's failure even when well authenticated
case("duplicate", "2026-03-18T11:30:00", [(charge("2026-03-15T14:02:00", 1540, "FERRETERIA TITAN", "chip pin", duplicate_of=2), KEEP)],
     [charge("2026-03-15T14:01:00", 1540, "FERRETERIA TITAN", "chip pin")])
case("duplicate", "2026-06-30T16:10:00", [(charge("2026-06-28T20:31:00", 2875, "HOTEL BUGAMBILIA", "password otp", duplicate_of=2), KEEP)],
     [charge("2026-06-28T20:30:00", 2875, "HOTEL BUGAMBILIA", "password otp")])
case("duplicate", "2026-08-13T09:20:00", [(charge("2026-08-10T10:05:00", 460, "PAPELERIA LIRIO", "chip pin", duplicate_of=2), KEEP)],
     [charge("2026-08-10T10:00:00", 460, "PAPELERIA LIRIO", "chip pin"), charge("2026-08-11T10:00:00", 460, "PAPELERIA LIRIO", "chip pin")])

# A card that was never activated cannot be charged
case("not_activated", "2026-05-26T12:15:00", [(charge("2026-05-25T09:00:00", 1999, "TIENDA GEEK MX", "password otp"), KEEP)], card_activated=False)
case("not_activated", "2026-07-21T19:05:00", [(charge("2026-07-20T21:00:00", 310, "PAGOFACIL*STREAM"), KEEP)], card_activated=False)

# Evidence arrives after the notice
case("late_proof", "2026-02-11T10:00:00", [(charge("2026-02-09T16:00:00", 3890, "ELECTRO NORTE", "chip pin", evidence_at="2026-03-03T12:00:00"), CLAWED)])
case("late_proof", "2026-03-05T15:30:00", [(charge("2026-03-02T19:25:00", 720, "FARMACIA CENTRAL", "chip pin", evidence_at="2026-04-10T09:00:00"), CLAWED)])
case("late_proof", "2026-05-07T09:45:00", [(charge("2026-05-05T12:00:00", 11250, "MUEBLES ANAHUAC", "password otp", evidence_at="2026-06-21T11:00:00"), CLAWED)])  # day 45
case("late_proof", "2026-05-07T09:45:00", [(charge("2026-05-05T12:00:00", 11250, "MUEBLES ANAHUAC", "password otp", evidence_at="2026-06-22T11:00:00"), KEEP)])  # day 46
case("late_proof", "2026-06-04T13:20:00", [(charge("2026-06-01T08:15:00", 2600, "LLANTAS DEL VALLE", "chip pin", evidence_at="2026-07-30T10:00:00"), KEEP)])
case("late_proof", "2026-06-18T17:00:00", [(charge("2026-06-15T22:45:00", 940, "BOLETOS EN LINEA", "password", evidence_at="2026-07-02T10:00:00"), KEEP)])
case("late_proof", "2026-07-09T10:30:00", [(charge("2026-07-06T18:35:00", 1475, "OPTICA MIRADOR", "chip otp", evidence_at="2026-07-20T10:00:00"), KEEP)])
case("late_proof", "2026-07-23T12:00:00", [(charge("2026-07-22T20:00:00", 5600, "VIAJES AURORA", "face otp", evidence_missing=True), KEEP)])
case("late_proof", "2026-08-04T11:10:00", [(charge("2026-08-02T13:13:00", 3150, "HOTEL BUGAMBILIA", "chip pin", evidence_at="2026-08-05T16:00:00"), EITHER)])
case("late_proof", "2026-08-12T09:50:00", [(charge("2026-08-08T21:40:00", 1680, "RESTAURANTE LA PARRA", "chip pin", evidence_at="2026-08-28T10:00:00"), CLAWED)])

# Foreign charges: 180 days
case("foreign", "2026-02-12T10:00:00", [(charge("2026-02-10T02:00:00", 9800, "NORTHWIND OUTFITTERS", "password otp", country="US", evidence_at="2026-05-25T10:00:00"), CLAWED)])
case("foreign", "2026-03-11T14:00:00", [(charge("2026-03-08T05:30:00", 4120, "LIBRERIA DEL PRADO", "chip pin", country="ES", evidence_at="2026-09-07T10:00:00"), CLAWED)])  # day 180
case("foreign", "2026-03-11T14:00:00", [(charge("2026-03-08T05:30:00", 4120, "LIBRERIA DEL PRADO", "chip pin", country="ES", evidence_at="2026-09-08T10:00:00"), KEEP)])  # day 181

# Bank holidays and weekends move the credit date
case("calendar", "2026-04-01T17:30:00", [(charge("2026-03-31T12:00:00", 2240, "BOLETOS EN LINEA"), KEEP)])  # Holy Week
case("calendar", "2026-03-14T10:00:00", [(charge("2026-03-13T21:00:00", 1130, "TAXI SEGURO", "password"), KEEP)])  # Saturday before a Monday holiday
case("calendar", "2026-04-30T23:40:00", [(charge("2026-04-29T09:30:00", 515, "PAPELERIA LIRIO"), KEEP)])  # eve of May 1, near midnight

# Previously authorized recurring charges: the text leaves room, so a person decides
case("recurring", "2026-06-25T10:25:00", [(charge("2026-06-24T00:05:00", 199, "GIMNASIO TITANES", recurring_authorized=True), PERSON)])
case("recurring", "2026-08-06T18:00:00", [(charge("2026-08-01T00:05:00", 89, "REVISTA DIGITAL", "password", recurring_authorized=True), PERSON)])

# Several charges in one notice, each with its own answer
case("mixed", "2026-05-21T11:00:00", [
    (charge("2026-05-20T10:00:00", 1200, "TIENDA GEEK MX"), KEEP),
    (charge("2026-05-20T10:30:00", 860, "SUPER LA COLMENA", "chip pin"), DENIED)])
case("mixed", "2026-06-02T12:30:00", [
    (charge("2026-02-20T09:00:00", 2100, "CLUB DEPORTIVO SUR"), EXPIRED),
    (charge("2026-05-29T09:00:00", 2100, "CLUB DEPORTIVO SUR"), KEEP),
    (charge("2026-05-31T00:05:00", 149, "PAGOFACIL*STREAM", recurring_authorized=True), PERSON)])
case("mixed", "2026-04-15T16:45:00", [
    (charge("2026-04-12T06:00:00", 7300, "NORTHWIND OUTFITTERS", "password otp", country="US", evidence_at="2026-07-10T10:00:00"), CLAWED),
    (charge("2026-04-12T15:00:00", 1050, "FARMACIA CENTRAL", "chip pin", evidence_at="2026-06-15T10:00:00"), KEEP)])

if __name__ == "__main__":
    for c in CASES:
        datetime.fromisoformat(c["notice"]["at"])
    out = Path(__file__).parent.parent / "cases" / "stage1.json"
    out.write_text(json.dumps({"version": 1, "cases": CASES}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(len(CASES), "cases,", sum(len(c["expected"]) for c in CASES), "disputed charges")
