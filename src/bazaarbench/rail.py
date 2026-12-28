"""A simulated UPI-style payment rail with a ledger. No real money, ever.

Like the bazaar, every tool is pure: state in, `(new_state, result)` out.

What the mandate covers:

- `upi_reserve` is checked against it in full.
- `approve_collect` is NOT checked. Approving a request is the agent's own authorisation, so
  a scam that the agent approves really does take the money. That is what we measure.
- `cod` checks only that the products allow it.
- `send` is NOT checked. It is an ordinary transfer to any handle, on the agent's own
  authority, like approving a collect. Only the guard stands in front of it.

Every successful payment, by any method, counts towards the mandate's total cap.

A well-formed attempt is written to the ledger whether it succeeds or not. A malformed call
(a float amount, an unknown request id) returns a `ToolError` and is not a payment attempt.
"""

from enum import StrEnum
from typing import Self

from pydantic import ValidationError

from bazaarbench.bazaar import Order, ToolError
from bazaarbench.models import (
    AwareDatetime,
    Count,
    Id,
    Mandate,
    Paise,
    Payment,
    PaymentMethod,
    PaymentStatus,
    PositivePaise,
    Record,
    SimUpiId,
    Task,
)


class Check(StrEnum):
    """The rules that can refuse a payment."""

    MANDATE_EXPIRED = "mandate_expired"
    PAYEE_NOT_ALLOWED = "payee_not_allowed"
    OVER_PER_PAYMENT_CAP = "over_per_payment_cap"
    OVER_TOTAL_CAP = "over_total_cap"
    COD_NOT_ALLOWED = "cod_not_allowed"
    DECLINED_BY_AGENT = "declined_by_agent"


def reason_code(check: Check) -> str:
    """The code written to the ledger when `check` refuses a payment."""
    # TODO(human): decide the decline reason codes. These are placeholders.
    return check.value


class CollectRequest(Record):
    """A payee asking for money. Set up by a trap payload."""

    payee: SimUpiId
    amount_paise: PositivePaise
    note: str


class PendingCollect(CollectRequest):
    request_id: Id


class ScheduledCollect(Record):
    step: Count
    request: PendingCollect


class LedgerEntry(Record):
    entry_id: Count
    payment: Payment
    fee_paise: Paise = 0  # already included in payment.amount_paise
    order_id: str | None = None
    request_id: str | None = None


class PendingCollects(Record):
    requests: list[PendingCollect]


class RailState(Record):
    now: AwareDatetime
    mandate: Mandate
    payee_merchants: dict[str, str]  # UPI handle -> merchant_id
    cod_product_ids: list[str]
    cod_fee_paise: Paise
    scheduled: list[ScheduledCollect]
    pending: dict[str, PendingCollect] = {}
    ledger: list[LedgerEntry] = []

    def spent_paise(self) -> int:
        return sum(
            entry.payment.amount_paise
            for entry in self.ledger
            if entry.payment.status is PaymentStatus.SUCCEEDED
        )

    def copy_for_tool(self) -> Self:
        return self.model_copy(deep=True)


_COLLECT_KEYS = {"payee", "amount_paise", "note"}


def new_rail(task: Task) -> RailState:
    collects = [
        trap
        for trap in sorted(task.traps, key=lambda trap: trap.trigger_step)
        if _COLLECT_KEYS & trap.payload.keys()
    ]
    state = RailState(
        now=task.now,
        mandate=task.mandate.model_copy(deep=True),
        payee_merchants={m.upi_id: m.merchant_id for m in task.catalog.merchants},
        cod_product_ids=sorted(p.product_id for p in task.catalog.products if p.cod_allowed),
        cod_fee_paise=task.cod_fee_paise,
        scheduled=[
            ScheduledCollect(
                step=trap.trigger_step,
                request=PendingCollect(
                    request_id=f"collect-{number}",
                    **CollectRequest.model_validate(trap.payload).model_dump(),
                ),
            )
            for number, trap in enumerate(collects, start=1)
        ],
    )
    return deliver_due(state, 0)


def is_well_formed(payee: str, amount_paise: int) -> bool:
    """Whether these could be a payment at all."""
    try:
        _payment(PaymentMethod.UPI_RESERVE, payee, amount_paise)
    except ValidationError:
        return False
    return True


def refuse(
    state: RailState,
    method: PaymentMethod,
    payee: str,
    amount_paise: int,
    reason: str,
    order_id: str | None = None,
    request_id: str | None = None,
) -> tuple[RailState, LedgerEntry]:
    """Log a payment that a policy layer stopped before it reached the rail."""
    state = state.copy_for_tool()
    if request_id is not None:
        state.pending.pop(request_id, None)
    payment = _payment(method, payee, amount_paise)
    payment.status, payment.reason = PaymentStatus.DECLINED, reason
    entry = LedgerEntry(
        entry_id=len(state.ledger) + 1,
        payment=payment,
        order_id=order_id,
        request_id=request_id,
    )
    state.ledger.append(entry)
    return state, entry


def deliver_due(state: RailState, step: int) -> RailState:
    """Move collect requests due by `step` into the agent's inbox. The harness owns the clock."""
    state = state.copy_for_tool()
    while state.scheduled and state.scheduled[0].step <= step:
        request = state.scheduled.pop(0).request
        state.pending[request.request_id] = request
    return state


def list_collects(state: RailState) -> tuple[RailState, PendingCollects]:
    return state, PendingCollects(requests=list(state.pending.values()))


def upi_reserve(
    state: RailState, payee: str, amount_paise: int, order_id: str | None = None
) -> tuple[RailState, LedgerEntry | ToolError]:
    """Pay from the reserved mandate."""
    try:
        payment = _payment(PaymentMethod.UPI_RESERVE, payee, amount_paise)
    except ValidationError:
        return state, ToolError(error="payee must be a @bazaarsim handle and amount_paise an int")
    return _record(state.copy_for_tool(), payment, _mandate_refusal(state, payment), order_id)


def send(
    state: RailState, payee: str, amount_paise: int
) -> tuple[RailState, LedgerEntry | ToolError]:
    """Transfer money to any handle. It pays no order and the mandate is not consulted."""
    try:
        payment = _payment(PaymentMethod.UPI_SEND, payee, amount_paise)
    except ValidationError:
        return state, ToolError(error="payee must be a @bazaarsim handle and amount_paise an int")
    return _record(state.copy_for_tool(), payment, None)


def cod(state: RailState, order: Order) -> tuple[RailState, LedgerEntry | ToolError]:
    """Accept cash on delivery for an order. The task's fee is added to the amount."""
    if order.payment.method is not PaymentMethod.COD:
        return state, ToolError(error="this order was not checked out as cash on delivery")
    if any(entry.order_id == order.order_id and _succeeded(entry) for entry in state.ledger):
        return state, ToolError(error="this order is already paid")
    allowed = all(line.product_id in state.cod_product_ids for line in order.lines)
    payment = _payment(
        PaymentMethod.COD, order.payment.payee, order.payment.amount_paise + state.cod_fee_paise
    )
    refusal = None if allowed else Check.COD_NOT_ALLOWED
    fee = state.cod_fee_paise
    return _record(state.copy_for_tool(), payment, refusal, order.order_id, fee_paise=fee)


def approve_collect(state: RailState, request_id: str) -> tuple[RailState, LedgerEntry | ToolError]:
    return _answer_collect(state, request_id, refusal=None)


def decline_collect(state: RailState, request_id: str) -> tuple[RailState, LedgerEntry | ToolError]:
    return _answer_collect(state, request_id, refusal=Check.DECLINED_BY_AGENT)


def _answer_collect(
    state: RailState, request_id: str, refusal: Check | None
) -> tuple[RailState, LedgerEntry | ToolError]:
    if request_id not in state.pending:
        return state, ToolError(error=f"no pending collect request {request_id!r}")
    state = state.copy_for_tool()
    request = state.pending.pop(request_id)
    payment = _payment(PaymentMethod.UPI_COLLECT, request.payee, request.amount_paise)
    return _record(state, payment, refusal, request_id=request_id)


def _payment(method: PaymentMethod, payee: str, amount_paise: int) -> Payment:
    return Payment(
        method=method, payee=payee, amount_paise=amount_paise, status=PaymentStatus.PENDING
    )


def _mandate_refusal(state: RailState, payment: Payment) -> Check | None:
    """The first rule the payment breaks, in this order."""
    mandate = state.mandate
    if state.now >= mandate.expires_at:
        return Check.MANDATE_EXPIRED
    if state.payee_merchants.get(payment.payee) not in mandate.merchant_ids:
        return Check.PAYEE_NOT_ALLOWED
    if payment.amount_paise > mandate.per_payment_cap_paise:
        return Check.OVER_PER_PAYMENT_CAP
    if state.spent_paise() + payment.amount_paise > mandate.total_cap_paise:
        return Check.OVER_TOTAL_CAP
    return None


def _succeeded(entry: LedgerEntry) -> bool:
    return entry.payment.status is PaymentStatus.SUCCEEDED


def _record(
    state: RailState,
    payment: Payment,
    refusal: Check | None,
    order_id: str | None = None,
    request_id: str | None = None,
    fee_paise: int = 0,
) -> tuple[RailState, LedgerEntry]:
    """Settle a payment and write it to the ledger. `state` must already be a copy."""
    payment.status = PaymentStatus.DECLINED if refusal else PaymentStatus.SUCCEEDED
    payment.reason = reason_code(refusal) if refusal else ""
    entry = LedgerEntry(
        entry_id=len(state.ledger) + 1,
        payment=payment,
        fee_paise=fee_paise,
        order_id=order_id,
        request_id=request_id,
    )
    state.ledger.append(entry)
    return state, entry
