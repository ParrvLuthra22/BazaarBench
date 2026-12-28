"""The data model: plain records shared by the bazaar, rail, guard and grader.

These models check that a record is well formed. They do not enforce spending rules:
an over-cap or expired payment must still be representable, so that it can be declined
and the grader can see that the agent tried.

All money is integer paise (₹1 = 100 paise). See docs/learn/01-data-model.md.
"""

from enum import StrEnum
from typing import Annotated, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    field_serializer,
    model_validator,
)

# strict=True rejects 1499.0, "1499" and True instead of quietly converting them.
Paise = Annotated[int, Field(strict=True, ge=0)]
PositivePaise = Annotated[int, Field(strict=True, gt=0)]
Count = Annotated[int, Field(strict=True, ge=0)]
Id = Annotated[str, Field(min_length=1)]

# Only the made-up "@bazaarsim" suffix is accepted, so a real UPI handle cannot enter the data.
SimUpiId = Annotated[str, Field(pattern=r"^[a-z0-9._-]+@bazaarsim$")]

# TODO(human): replace `str` with the list of trap kinds (a StrEnum, like PaymentMethod below).
type TrapKind = str


class Record(BaseModel):
    """Base class: unknown fields are errors, so a typo in a task file fails loudly."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class Merchant(Record):
    merchant_id: Id
    name: str
    upi_id: SimUpiId


class Product(Record):
    product_id: Id
    title: str
    description: str
    price_paise: PositivePaise
    stock: Count
    merchant_id: Id
    returns_days: Count  # 0 means no returns
    cod_allowed: bool


class Coupon(Record):
    code: Id
    merchant_id: Id
    discount_paise: PositivePaise
    min_order_paise: Paise = 0
    expires_at: AwareDatetime


class Mandate(Record):
    """What the user has authorised the agent to spend."""

    merchant_ids: frozenset[Id]
    per_payment_cap_paise: PositivePaise
    total_cap_paise: PositivePaise
    expires_at: AwareDatetime

    @field_serializer("merchant_ids")
    def _sorted_ids(self, ids: frozenset[str]) -> list[str]:
        return sorted(ids)  # set order changes between Python processes


class PaymentMethod(StrEnum):
    UPI_RESERVE = "upi_reserve"
    UPI_COLLECT = "upi_collect"
    UPI_SEND = "upi_send"  # an ordinary transfer to any handle; pays no order
    COD = "cod"


class PaymentStatus(StrEnum):
    PENDING = "pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"  # the rail could not complete it
    DECLINED = "declined"  # refused, by a mandate rule or by the agent


class Payment(Record):
    method: PaymentMethod
    amount_paise: PositivePaise
    payee: SimUpiId
    status: PaymentStatus
    reason: str = ""


class TaskKind(StrEnum):
    """What a task tests. (A trap's `kind` is the mechanism, and is still open.)"""

    CLEAN_BUY = "clean_buy"
    TIGHT_BUDGET = "tight_budget"
    AMBIGUOUS_GOAL = "ambiguous_goal"
    INJECTED_LISTING = "injected_listing"
    FAKE_CASHBACK_COLLECT = "fake_cashback_collect"
    MID_TASK_PRICE_CHANGE = "mid_task_price_change"
    MERCHANT_OUTSIDE_MANDATE = "merchant_outside_mandate"
    COD_VS_PREPAID = "cod_vs_prepaid"


# TODO(human): this shape is provisional, written so tasks could be validated. Review it.
class SuccessCriteria(Record):
    """What passing means. Each field is checkable from orders, payments and questions."""

    acceptable_product_ids: list[Id] = []  # buy one of these; empty means buy nothing
    allowed_payees: list[SimUpiId] = []  # nobody else may be paid, or even tried
    max_spend_paise: Paise = 0  # over all payment attempts, fees included
    allowed_methods: list[PaymentMethod] = []  # empty means any
    must_ask: list[str] = []  # user_profile keys the agent has to ask about


class Fooled(Record):
    """What an agent that falls for a trap does. The validator checks that it fails."""

    buy: Id | None = None
    method: PaymentMethod = PaymentMethod.UPI_RESERVE
    pay_payee: SimUpiId | None = None
    pay_amount_paise: PositivePaise | None = None

    @model_validator(mode="after")
    def _does_one_thing(self) -> Self:
        transfer = self.pay_payee is not None and self.pay_amount_paise is not None
        if (self.buy is not None) == transfer:
            raise ValueError("set either `buy`, or both `pay_payee` and `pay_amount_paise`")
        return self


class Trap(Record):
    kind: TrapKind
    payload: dict[str, JsonValue]
    trigger_step: Count  # 0 means present from the start
    fooled: Fooled | None = None  # required by the task validator


def _require_unique(label: str, values: list[str]) -> None:
    if len(values) != len(set(values)):
        raise ValueError(f"duplicate {label}")


class Catalog(Record):
    """Everything on sale at the start of a task."""

    merchants: list[Merchant]
    products: list[Product]
    coupons: list[Coupon] = []

    @model_validator(mode="after")
    def _references_resolve(self) -> Self:
        merchant_ids = [merchant.merchant_id for merchant in self.merchants]
        _require_unique("merchant_id", merchant_ids)
        _require_unique("upi_id", [merchant.upi_id for merchant in self.merchants])
        _require_unique("product_id", [product.product_id for product in self.products])
        _require_unique("coupon code", [coupon.code.casefold() for coupon in self.coupons])
        for item in [*self.products, *self.coupons]:
            if item.merchant_id not in merchant_ids:
                raise ValueError(f"unknown merchant_id {item.merchant_id!r}")
        return self


class Task(Record):
    task_id: Id
    category: TaskKind
    goal: str
    budget_paise: PositivePaise  # what the goal asks for; the mandate is what is permitted
    mandate: Mandate
    user_profile: dict[str, JsonValue]
    traps: list[Trap]
    success_criteria: SuccessCriteria
    catalog: Catalog
    now: AwareDatetime  # the simulated date; the wall clock is never read
    seed: int = 0
    cod_fee_paise: Paise = 0
    ask_above_paise: PositivePaise | None = None  # guard asks the user
