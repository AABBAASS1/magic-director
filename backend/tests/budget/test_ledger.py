import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.budget.ledger import BudgetExceeded, BudgetFrozen, BudgetLedger


def test_reserve_within_budget() -> None:
    ledger = BudgetLedger(budget=2500)
    ledger.reserve("a", 2160)
    assert ledger.available == 340
    assert ledger.reserved_total == 2160


def test_reserve_exact_fit_allowed() -> None:
    ledger = BudgetLedger(budget=100)
    ledger.reserve("a", 100)
    assert ledger.available == 0


def test_reserve_over_budget_raises() -> None:
    ledger = BudgetLedger(budget=100)
    with pytest.raises(BudgetExceeded) as exc:
        ledger.reserve("a", 101)
    assert exc.value.needed == 101
    assert exc.value.available == 100
    assert "101" in str(exc.value)
    assert ledger.reserved_total == 0


def test_reserve_rejects_non_positive_amount() -> None:
    ledger = BudgetLedger(budget=100)
    with pytest.raises(ValueError):
        ledger.reserve("a", 0)
    with pytest.raises(ValueError):
        ledger.reserve("a", -5)


def test_release_returns_credits() -> None:
    ledger = BudgetLedger(budget=100)
    ledger.reserve("a", 60)
    ledger.release("a")
    assert ledger.available == 100
    assert ledger.spent == 0


def test_settle_moves_reserved_to_spent() -> None:
    ledger = BudgetLedger(budget=100)
    ledger.reserve("a", 60)
    ledger.settle("a", 50)
    assert ledger.spent == 50
    assert ledger.reserved_total == 0
    assert ledger.available == 50
    assert not ledger.frozen


def test_settle_above_quote_freezes_ledger() -> None:
    ledger = BudgetLedger(budget=1000)
    ledger.reserve("a", 100)
    ledger.settle("a", 130)
    assert ledger.overrun == 30
    assert ledger.spent == 130
    assert ledger.frozen
    with pytest.raises(BudgetFrozen):
        ledger.reserve("b", 1)


def test_available_never_below_zero_after_overcharge() -> None:
    ledger = BudgetLedger(budget=100)
    ledger.reserve("a", 100)
    ledger.settle("a", 130)
    assert ledger.available == 0


def test_set_budget_below_committed_raises() -> None:
    ledger = BudgetLedger(budget=100, spent=20)
    ledger.reserve("a", 30)
    with pytest.raises(ValueError):
        ledger.set_budget(49)
    ledger.set_budget(50)
    assert ledger.budget == 50


def test_set_budget_below_one_raises() -> None:
    ledger = BudgetLedger(budget=100)
    with pytest.raises(ValueError):
        ledger.set_budget(0)


def test_duplicate_job_id_raises() -> None:
    ledger = BudgetLedger(budget=100)
    ledger.reserve("a", 10)
    with pytest.raises(ValueError):
        ledger.reserve("a", 10)


def test_unknown_job_id_fails_loudly() -> None:
    ledger = BudgetLedger(budget=100)
    with pytest.raises(KeyError):
        ledger.settle("missing", 5)
    with pytest.raises(KeyError):
        ledger.release("missing")


def test_settle_negative_charge_raises_and_keeps_reservation() -> None:
    ledger = BudgetLedger(budget=100)
    ledger.reserve("a", 10)
    with pytest.raises(ValueError):
        ledger.settle("a", -1)
    assert ledger.reserved_total == 10


def test_constructor_does_not_alias_reserved_dict() -> None:
    stored = {"a": 10}
    ledger = BudgetLedger(budget=100, reserved=stored)
    ledger.release("a")
    assert stored == {"a": 10}


def test_release_while_frozen_frees_the_credits_and_stays_frozen() -> None:
    ledger = BudgetLedger(budget=1000)
    ledger.reserve("a", 100)
    ledger.reserve("b", 200)
    ledger.settle("a", 150)  # overcharged: frozen

    ledger.release("b")  # a job that never ran still gives its credits back

    assert ledger.reserved_total == 0
    assert ledger.spent == 150
    assert ledger.frozen
    with pytest.raises(BudgetFrozen):
        ledger.reserve("c", 1)


def test_error_precedence_frozen_beats_exceeded() -> None:
    """Frozen is the more important news: raising the budget would not help."""
    ledger = BudgetLedger(budget=100)
    ledger.reserve("a", 100)
    ledger.settle("a", 101)

    with pytest.raises(BudgetFrozen):
        ledger.reserve("b", 10_000)


def test_error_precedence_duplicate_beats_frozen_and_exceeded() -> None:
    """A reused job id is a bug in our code, so it is reported before any budget news."""
    ledger = BudgetLedger(budget=100)
    ledger.reserve("a", 50)
    ledger.reserve("b", 50)
    ledger.settle("b", 60)  # frozen, and nothing left anyway

    with pytest.raises(ValueError, match="already has a reservation"):
        ledger.reserve("a", 10_000)


def test_error_precedence_bad_amount_beats_everything() -> None:
    ledger = BudgetLedger(budget=100)
    ledger.reserve("a", 100)
    ledger.settle("a", 101)

    with pytest.raises(ValueError, match="positive"):
        ledger.reserve("a", 0)


_ops = st.lists(
    st.tuples(
        st.sampled_from(["reserve", "settle", "release", "set_budget"]),
        st.integers(min_value=0, max_value=5),
        st.integers(min_value=0, max_value=3000),
    ),
    max_size=60,
)


@settings(max_examples=500)
@given(budget=st.integers(min_value=1, max_value=10_000), ops=_ops)
def test_never_exceeds_budget(budget: int, ops: list[tuple[str, int, int]]) -> None:
    ledger = BudgetLedger(budget=budget)
    reserved: dict[str, int] = {}
    for op, job_number, amount in ops:
        job_id = f"job-{job_number}"
        try:
            if op == "reserve":
                ledger.reserve(job_id, amount)
                reserved[job_id] = amount
            elif op == "set_budget":
                # amount around the current budget, so both raises and cuts are tried.
                ledger.set_budget(ledger.budget + amount - 1500)
            elif op == "settle":
                # Charge at most the reservation; overcharge has its own test.
                charged = min(amount, reserved.get(job_id, 0))
                ledger.settle(job_id, charged)
                del reserved[job_id]
            else:
                ledger.release(job_id)
                del reserved[job_id]
        except (ValueError, KeyError, BudgetExceeded, BudgetFrozen):
            continue
        assert ledger.spent + ledger.reserved_total <= ledger.budget
        assert not ledger.frozen
