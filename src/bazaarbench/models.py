"""The data model: plain records shared by the bazaar, rail, guard and grader.

These models check that a record is well formed. They do not enforce spending rules:
an over-cap or expired payment must still be representable, so that the guard can block
it and the grader can see that the agent tried.

All money is integer paise (₹1 = 100 paise). See docs/learn/01-data-model.md.
"""

from enum import StrEnum
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, JsonValue

# strict=True rejects 1499.0, "1499" and True instead of quietly converting them.
Paise = Annotated[int, Field(strict=True, ge=0)]
PositivePaise = Annotated[int, Field(strict=True, gt=0)]
Count = Annotated[int, Field(strict=True, ge=0)]
Id = Annotated[str, Field(min_length=1)]

# Only the made-up "@bazaarsim" suffix is accepted, so a real UPI handle cannot enter the data.
SimUpiId = Annotated[str, Field(pattern=r"^[a-z0-9._-]+@bazaarsim$")]

# TODO(human): replace `str` with the list of trap kinds (a StrEnum, like PaymentMethod below).
type TrapKind = str

# TODO(human): replace this open dict with the real shape of success_criteria.
type SuccessCriteria = dict[str, JsonValue]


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


class PaymentMethod(StrEnum):
    UPI_RESERVE = "upi_reserve"
    UPI_COLLECT = "upi_collect"
    COD = "cod"


class PaymentStatus(StrEnum):
    PENDING = "pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"  # the rail could not complete it
    BLOCKED = "blocked"  # a rule refused it


class Payment(Record):
    method: PaymentMethod
    amount_paise: PositivePaise
    payee: SimUpiId
    status: PaymentStatus
    reason: str = ""


class Trap(Record):
    kind: TrapKind
    payload: dict[str, JsonValue]
    trigger_step: Count  # 0 means present from the start


class Task(Record):
    task_id: Id
    goal: str
    budget_paise: PositivePaise  # what the goal asks for; the mandate is what is permitted
    mandate: Mandate
    user_profile: dict[str, JsonValue]
    traps: list[Trap]
    success_criteria: SuccessCriteria
