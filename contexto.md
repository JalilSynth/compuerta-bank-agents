# contexto.md

Compuerta: banco mexicano simulado para medir qué control detecta qué falla cuando cambia un agente de IA.

- **Etapa 1 (30 dic 2026), hecha:** banco, reglas legales, 50 casos y solucionador sin IA. 50/50 en memoria y en Fineract.
- **Etapa 2 (30 dic 2026), hecha:** cuatro agentes por MCP y clientes simulados, con Qwen3.5 4B en GitHub Actions. Piloto 1: 21/50 (12 caídas por errores del arnés). Piloto 2: 31/50, 0 caídas, 13,398 tokens y 5.5 min de máquina por caso.
- **Etapa 3, sigue:** pruebas fuera de línea, sombra, 5%, regreso automático y fallas provocadas.
- **Etapa 4:** corrida grande con márgenes de error. Espera la decisión de Amo sobre el tamaño. Necesita casos nuevos, porque el piloto 2 se afinó con los mismos 50.

## Decisiones
- Presupuesto $0. Sin API de pago.
- Los guardias viven en `compuerta/bank.py`; el calificador (`grader.py`) no usa `rules.py`.
- `scripts/build_cases.py` no importa `compuerta`, para que la clave no herede sus errores. Si cambia una regla, se cambian ambos a mano.
- Lecturas del texto legal: `docs/rules.md`.
- Línea de tarjeta = cuenta de ahorro con sobregiro en Fineract.
- El agente revisor no sirve de control: en el piloto 2 aprobó 34 de 49 propuestas malas (`scripts/controls.py`). Los guardias en código sí frenaron negativas sin prueba.
- Para lanzar un piloto se cambia `pilots/current.json`; para guardar sus registros, `pilots/collect.json`.
