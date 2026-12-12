"""Budget ledger: the hard cap on spend.

Pure Python, no database. The invariant it protects is
``spent + reserved_total <= budget`` (until a provider overcharges, which
freezes the ledger). Callers reserve credits before submitting a job, then
settle with the real charge or release if the job never ran.
"""


class BudgetExceeded(Exception):
    """A reservation needs more credits than are available."""

    def __init__(self, needed: int, available: int) -> None:
        super().__init__(f"Needs {needed} credits but only {available} are available")
        self.needed = needed
        self.available = available


class BudgetFrozen(Exception):
    """A provider charged more than quoted, so no further spend is allowed."""

    def __init__(self) -> None:
        super().__init__("Budget is frozen: a provider charged more than its quote")


class BudgetLedger:
    def __init__(
        self,
        budget: int,
        spent: int = 0,
        reserved: dict[str, int] | None = None,
        overrun: int = 0,
    ) -> None:
        # No validation here: a ledger rebuilt from the database must load
        # whatever was stored. Only set_budget enforces rules.
        self.budget = budget
        self.spent = spent
        self.overrun = overrun
        # Copy so the caller's dict is never changed behind its back.
        self._reserved: dict[str, int] = dict(reserved) if reserved else {}

    @property
    def reserved_total(self) -> int:
        return sum(self._reserved.values())

    @property
    def available(self) -> int:
        return max(0, self.budget - self.spent - self.reserved_total)

    @property
    def frozen(self) -> bool:
        return self.overrun > 0

    def reserve(self, job_id: str, amount: int) -> None:
        """Hold ``amount`` credits for a job about to be submitted."""
        if amount <= 0:
            raise ValueError("Reservation amount must be positive")
        if job_id in self._reserved:
            raise ValueError(f"Job {job_id!r} already has a reservation")
        if self.frozen:
            raise BudgetFrozen()
        if amount > self.available:
            raise BudgetExceeded(needed=amount, available=self.available)
        self._reserved[job_id] = amount

    def settle(self, job_id: str, charged: int) -> None:
        """Replace a reservation with the real charge.

        A charge above the reserved quote is recorded as overrun, which
        freezes the ledger. Unknown job ids raise KeyError: a missing
        reservation is a bug and must not pass silently.
        """
        reserved_amount = self._reserved[job_id]
        if charged < 0:
            raise ValueError("Charged amount cannot be negative")
        del self._reserved[job_id]
        self.spent += charged
        if charged > reserved_amount:
            self.overrun += charged - reserved_amount

    def release(self, job_id: str) -> None:
        """Drop a reservation for a job that never ran. Unknown id: KeyError."""
        del self._reserved[job_id]

    def set_budget(self, new_budget: int) -> None:
        """Change the cap, never below what is already spent or reserved."""
        if new_budget < 1:
            raise ValueError("Budget must be at least 1")
        if new_budget < self.spent + self.reserved_total:
            raise ValueError("Budget cannot be below credits already spent or reserved")
        self.budget = new_budget
