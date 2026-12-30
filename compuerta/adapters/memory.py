"""In-process core for fast tests. Same behaviour as the Fineract adapter."""

from datetime import date
from itertools import count

from .base import CoreError, Entry


class MemoryCore:
    def __init__(self) -> None:
        self._accounts: dict[str, list[Entry]] = {}
        self._ids = count(1)

    def open_account(self, holder: str, opened: date) -> str:
        account = f"A{next(self._ids)}"
        self._accounts[account] = []
        return account

    def _get(self, account: str) -> list[Entry]:
        if account not in self._accounts:
            raise CoreError(f"unknown account {account}")
        return self._accounts[account]

    def post(self, account: str, day: date, cents: int, reference: str) -> str:
        if cents == 0:
            raise CoreError("zero amount")
        entries = self._get(account)
        entry = Entry(f"T{next(self._ids)}", account, day, cents, reference)
        entries.append(entry)
        return entry.id

    def entries(self, account: str) -> list[Entry]:
        return list(self._get(account))

    def balance(self, account: str) -> int:
        return sum(e.cents for e in self._get(account))
