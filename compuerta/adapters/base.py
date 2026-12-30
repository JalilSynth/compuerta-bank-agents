"""The slice of a core banking system that Compuerta needs."""

from dataclasses import dataclass
from datetime import date
from typing import Protocol


class CoreError(RuntimeError):
    """The core refused or failed an operation."""


@dataclass(frozen=True)
class Entry:
    id: str
    account: str
    day: date
    cents: int  # negative: charge, positive: credit
    reference: str


class Core(Protocol):
    def open_account(self, holder: str, opened: date) -> str: ...

    def post(self, account: str, day: date, cents: int, reference: str) -> str: ...

    def entries(self, account: str) -> list[Entry]: ...

    def balance(self, account: str) -> int: ...
