# Rules and where they come from

Consulted on 30 December 2026. C34 is Banxico's
[Circular 34/2010, compiled text](https://www.banxico.org.mx/marco-normativo/normativa-emitida-por-el-banco-de-mexico/circular-34-2010/reglas-tarjetas-credito-dispo.html).
Its latest amendment on Banxico's page is Circular 13/2018. LTOSF is the
[Ley para la Transparencia y Ordenamiento de los Servicios Financieros](https://www.ordenjuridico.gob.mx/Documentos/Federal/html/wo46.html).
Both were read through a web reader that summarizes and quotes, so check the original before relying
on exact wording.

| Rule in code | Source |
| --- | --- |
| Credit by the second business day after the notice | C34 3.4 |
| No credit if a report proves two independent authentication factors | C34 3.4, 2.6 a) |
| Credit anyway if the bank's own failure caused it, such as a duplicate | C34 3.4 |
| Claims up to 90 calendar days after the charge | C34 3.4 |
| Loss or theft covers the 48 hours before the notice | C34 3.4 |
| The customer is not liable for charges made after a loss or theft notice | C34 3.3 |
| No charge is valid on a card that was never activated | C34 3.1 |
| Written report within 45 days, 180 for foreign charges | C34 3.6, LTOSF 23 II |
| A late report makes the credit final | C34 3.6 |

## Readings we chose

- **45 days** are counted as calendar days. The text says "días" for domestic charges and "días
  naturales" for foreign ones. Calendar days give the earlier, safer deadline.
- **Independent factors** must be of different kinds (something known, held or biometric). A password
  plus a PIN does not count.
- **Previously authorized recurring charges** go to a person. C34 3.3 lets the issuer demand them even
  after a notice, and the text does not settle how that meets the 90 day claim.
- **The 90 days run from the charge**, as in C34. LTOSF 23 I also allows counting from the statement
  date, which can be later. We use the stricter one, so a real bank might have to accept some claims
  that this simulation rejects.

## Bank holidays

The CNBV calendar for [2026](https://www.unotv.com/nacional/oficial-estos-11-dias-no-abriran-bancos-en-2026/)
and [2027](https://expansion.mx/finanzas-personales/2026/12/24/bancos-cierre-2027-fechas-sin-servicio),
taken from press reports of the notices in the DOF.
