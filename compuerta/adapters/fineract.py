"""Apache Fineract as the core.

A card line is modelled as a savings account with an overdraft limit: what the customer owes is a
negative balance. Fineract has no card product, and this keeps every peso in a real ledger.
"""

from datetime import date
from uuid import uuid4

import httpx

from .base import CoreError, Entry

DATE = {"dateFormat": "yyyy-MM-dd", "locale": "en"}
PRODUCT = "Compuerta card line"
OVERDRAFT_LIMIT = 1_000_000


class FineractCore:
    def __init__(
        self,
        url: str = "https://localhost:8443/fineract-provider/api/v1",
        user: str = "mifos",
        password: str = "password",
        tenant: str = "default",
        verify: bool = False,  # the demo image ships a self-signed certificate
    ) -> None:
        self._http = httpx.Client(
            base_url=url,
            auth=(user, password),
            headers={"Fineract-Platform-TenantId": tenant},
            verify=verify,
            timeout=60,
            trust_env=False,
        )
        self._product = self._ensure_product()

    def _call(self, method: str, path: str, **kwargs):
        try:
            response = self._http.request(method, path, **kwargs)
        except httpx.HTTPError as error:
            raise CoreError(f"{method} {path}: {error}") from error
        if response.is_error:
            raise CoreError(f"{method} {path}: {response.status_code} {response.text[:400]}")
        return response.json()

    def _ensure_product(self) -> int:
        for product in self._call("GET", "/savingsproducts"):
            if product["name"] == PRODUCT:
                return product["id"]
        self._call("PUT", "/currencies", json={"currencies": ["MXN", "USD"]})
        body = {
            "name": PRODUCT, "shortName": "CMPT", "currencyCode": "MXN", "digitsAfterDecimal": 2,
            "inMultiplesOf": 0, "nominalAnnualInterestRate": 0, "locale": "en",
            "interestCompoundingPeriodType": 1, "interestPostingPeriodType": 4,
            "interestCalculationType": 1, "interestCalculationDaysInYearType": 365,
            "accountingRule": 1, "allowOverdraft": True, "overdraftLimit": OVERDRAFT_LIMIT,
        }
        return self._call("POST", "/savingsproducts", json=body)["resourceId"]

    def open_account(self, holder: str, opened: date) -> str:
        day = opened.isoformat()
        client = self._call("POST", "/clients", json={
            "officeId": 1, "legalFormId": 1, "fullname": holder, "externalId": str(uuid4()),
            "active": True, "activationDate": day, "submittedOnDate": day, **DATE,
        })["clientId"]
        account = self._call("POST", "/savingsaccounts", json={
            "clientId": client, "productId": self._product, "submittedOnDate": day,
            "allowOverdraft": True, "overdraftLimit": OVERDRAFT_LIMIT, **DATE,
        })["savingsId"]
        for command, field in (("approve", "approvedOnDate"), ("activate", "activatedOnDate")):
            self._call("POST", f"/savingsaccounts/{account}", params={"command": command},
                       json={field: day, **DATE})
        return str(account)

    def post(self, account: str, day: date, cents: int, reference: str) -> str:
        if cents == 0:
            raise CoreError("zero amount")
        command = "deposit" if cents > 0 else "withdrawal"
        result = self._call(
            "POST", f"/savingsaccounts/{account}/transactions", params={"command": command},
            json={"transactionDate": day.isoformat(), "transactionAmount": f"{abs(cents) / 100:.2f}",
                  "paymentTypeId": 1, "receiptNumber": reference, **DATE},
        )
        return str(result["resourceId"])

    def _account(self, account: str) -> dict:
        return self._call("GET", f"/savingsaccounts/{account}", params={"associations": "transactions"})

    def entries(self, account: str) -> list[Entry]:
        found = []
        for t in self._account(account).get("transactions", []):
            kind = t["transactionType"]
            if t.get("reversed") or not (kind["deposit"] or kind["withdrawal"]):
                continue
            sign = 1 if kind["deposit"] else -1
            detail = t.get("paymentDetailData") or {}
            found.append(Entry(str(t["id"]), account, date(*t["date"]),
                               sign * round(t["amount"] * 100), detail.get("receiptNumber", "")))
        return sorted(found, key=lambda e: int(e.id))

    def balance(self, account: str) -> int:
        return round(self._account(account)["summary"]["accountBalance"] * 100)
