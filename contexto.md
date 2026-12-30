# contexto.md

Compuerta: banco mexicano simulado para medir qué control detecta qué falla cuando cambia un agente de IA.

- **Etapa 1 (30 dic 2026), hecha:** banco, reglas legales, 50 casos y solucionador sin IA. 50/50 en memoria y en Fineract.
- **Etapa 2, sigue:** agentes por MCP (recepción, investigación, dictamen, revisión) y clientes simulados en español de México. Medir tokens por caso en un piloto de 50 antes de cualquier corrida grande.
- **Etapa 3:** pruebas fuera de línea, sombra, 5%, regreso automático y fallas provocadas.
- **Etapa 4:** corrida grande con márgenes de error.

## Decisiones
- Presupuesto $0. Sin API de pago.
- Los guardias viven en `compuerta/bank.py`; el calificador (`grader.py`) no usa `rules.py`.
- `scripts/build_cases.py` no importa `compuerta`, para que la clave no herede sus errores. Si cambia una regla, se cambian ambos a mano.
- Lecturas del texto legal: `docs/rules.md`.
- Línea de tarjeta = cuenta de ahorro con sobregiro en Fineract.
