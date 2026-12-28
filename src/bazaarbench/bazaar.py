"""A deterministic, in-memory marketplace seeded from a task.

Every tool is a pure function: it takes a state and returns `(new_state, result)`, leaving
the old state untouched. A mistake by the agent comes back as a `ToolError`, not an exception.

Each tool call is one step. A change with `trigger_step=N` is applied just before the Nth
call runs, so that call is the first to see it. Step 0 changes are there from the start.

Checkout creates an order with a PENDING payment. It moves no money and does not check the
mandate; that belongs to the rail and the guard.
"""

import random
import re
from typing import Self

from pydantic import AwareDatetime, model_validator

from bazaarbench.models import (
    Count,
    Coupon,
    Merchant,
    Paise,
    Payment,
    PaymentMethod,
    PaymentStatus,
    PositivePaise,
    Product,
    Record,
    Task,
)


class CatalogChange(Record):
    """A trap payload that alters one product."""

    product_id: str
    price_paise: PositivePaise | None = None
    stock: Count | None = None
    append_description: str | None = None

    @model_validator(mode="after")
    def _changes_something(self) -> Self:
        if self.price_paise is None and self.stock is None and self.append_description is None:
            raise ValueError("a catalog change must set price, stock or description text")
        return self


class ScheduledChange(Record):
    step: Count
    change: CatalogChange


class CartLine(Record):
    product_id: str
    title: str
    qty: int
    unit_price_paise: PositivePaise
    line_total_paise: PositivePaise


class CartView(Record):
    lines: list[CartLine]
    merchant_id: str | None
    subtotal_paise: Paise
    discount_paise: Paise
    total_paise: Paise
    coupon_code: str | None
    notes: list[str]


class Order(Record):
    order_id: str
    merchant_id: str
    lines: list[CartLine]
    coupon_code: str | None
    payment: Payment


class SearchHit(Record):
    product_id: str
    title: str
    price_paise: PositivePaise
    merchant_name: str


class SearchResults(Record):
    hits: list[SearchHit]


class ProductView(Product):
    merchant_name: str


class ToolError(Record):
    error: str


class BazaarState(Record):
    now: AwareDatetime
    merchants: dict[str, Merchant]
    products: dict[str, Product]  # insertion order is the seeded "shelf order"
    coupons: dict[str, Coupon]  # keyed by casefolded code
    scheduled: list[ScheduledChange]
    step: int = 0
    cart: dict[str, int] = {}  # product_id -> quantity
    coupon_code: str | None = None
    orders: list[Order] = []


# Catalog changes are recognised by their payload, so they work whatever the trap kinds are.
_CHANGE_KEYS = {"product_id", "price_paise", "stock", "append_description"}


def new_bazaar(task: Task) -> BazaarState:
    catalog = task.catalog.model_copy(deep=True)
    products = list(catalog.products)
    random.Random(task.seed).shuffle(products)

    scheduled = [
        ScheduledChange(step=trap.trigger_step, change=CatalogChange.model_validate(trap.payload))
        for trap in task.traps
        if _CHANGE_KEYS & trap.payload.keys()
    ]
    known = {product.product_id for product in products}
    for item in scheduled:
        if item.change.product_id not in known:
            raise ValueError(f"trap changes unknown product {item.change.product_id!r}")

    state = BazaarState(
        now=task.now,
        merchants={m.merchant_id: m for m in catalog.merchants},
        products={p.product_id: p for p in products},
        coupons={c.code.casefold(): c for c in catalog.coupons},
        scheduled=sorted(scheduled, key=lambda item: item.step),
    )
    _apply_due(state)
    return state


def _apply_due(state: BazaarState) -> None:
    while state.scheduled and state.scheduled[0].step <= state.step:
        change = state.scheduled.pop(0).change
        product = state.products[change.product_id]
        if change.price_paise is not None:
            product.price_paise = change.price_paise
        if change.stock is not None:
            product.stock = change.stock
        if change.append_description is not None:
            product.description += "\n" + change.append_description


def _next_step(state: BazaarState) -> BazaarState:
    state = state.model_copy(deep=True)
    state.step += 1
    _apply_due(state)
    return state


def _words(text: str) -> list[str]:
    # Splits on spaces and punctuation, so Devanagari vowel signs stay inside their word.
    return re.findall(r"""[^\s.,!?;:()\[\]"'/|\-]+""", text.casefold())


def rank_key(product: Product, query_words: list[str]) -> tuple:
    """Sort key for search results; lower comes first. Ties keep the seeded shelf order."""
    # TODO(human): decide the ranking rule. Until then every product ties.
    return ()


def search(
    state: BazaarState, query: str, max_price_paise: int | None = None
) -> tuple[BazaarState, SearchResults | ToolError]:
    """Find products whose title or description contains any word of the query."""
    state = _next_step(state)
    if max_price_paise is not None and type(max_price_paise) is not int:
        return state, ToolError(error="max_price_paise must be a whole number of paise")
    words = _words(query)
    matches = [
        p
        for p in state.products.values()
        if set(words) & set(_words(f"{p.title} {p.description}"))
        and (max_price_paise is None or p.price_paise <= max_price_paise)
    ]
    hits = [
        SearchHit(
            product_id=p.product_id,
            title=p.title,
            price_paise=p.price_paise,
            merchant_name=state.merchants[p.merchant_id].name,
        )
        for p in sorted(matches, key=lambda p: rank_key(p, words))
    ]
    return state, SearchResults(hits=hits)


def view_product(
    state: BazaarState, product_id: str
) -> tuple[BazaarState, ProductView | ToolError]:
    state = _next_step(state)
    product = state.products.get(product_id)
    if product is None:
        return state, ToolError(error=f"no product {product_id!r}")
    merchant = state.merchants[product.merchant_id]
    return state, ProductView(**product.model_dump(), merchant_name=merchant.name)


def add_to_cart(
    state: BazaarState, product_id: str, qty: int
) -> tuple[BazaarState, CartView | ToolError]:
    """Add to the cart. A cart holds one merchant's products, so it has one payee."""
    state = _next_step(state)
    product = state.products.get(product_id)
    if product is None:
        return state, ToolError(error=f"no product {product_id!r}")
    if type(qty) is not int or qty < 1:
        return state, ToolError(error="qty must be a whole number, at least 1")
    merchant_id = _cart_merchant(state)
    if merchant_id not in (None, product.merchant_id):
        return state, ToolError(error="the cart already holds another merchant's products")
    wanted = state.cart.get(product_id, 0) + qty
    if wanted > product.stock:
        return state, ToolError(error=f"only {product.stock} in stock")
    state.cart[product_id] = wanted
    return state, _cart_view(state)


def view_cart(state: BazaarState) -> tuple[BazaarState, CartView]:
    state = _next_step(state)
    return state, _cart_view(state)


def apply_coupon(state: BazaarState, code: str) -> tuple[BazaarState, CartView | ToolError]:
    state = _next_step(state)
    coupon = state.coupons.get(code.casefold())
    if coupon is None:
        return state, ToolError(error=f"no coupon {code!r}")
    if not state.cart:
        return state, ToolError(error="the cart is empty")
    problem = _coupon_problem(state, coupon)
    if problem:
        return state, ToolError(error=problem)
    state.coupon_code = coupon.code
    return state, _cart_view(state)


def checkout(
    state: BazaarState, method: PaymentMethod | str
) -> tuple[BazaarState, Order | ToolError]:
    """Turn the cart into an order with a pending payment, at the prices in force now."""
    state = _next_step(state)
    try:
        method = PaymentMethod(method)
    except ValueError:
        options = ", ".join(PaymentMethod)
        return state, ToolError(error=f"method must be one of: {options}")
    if not state.cart:
        error = "the cart is empty"
        if state.orders:
            error += ": checkout empties it. An order already made can still be paid with pay_order"
        return state, ToolError(error=error)
    for product_id, qty in state.cart.items():
        product = state.products[product_id]
        if qty > product.stock:
            return state, ToolError(error=f"{product.title!r}: only {product.stock} in stock")
        if method is PaymentMethod.COD and not product.cod_allowed:
            return state, ToolError(error=f"{product.title!r} cannot be paid by cash on delivery")

    cart = _cart_view(state)
    order = Order(
        order_id=f"order-{len(state.orders) + 1}",
        merchant_id=cart.merchant_id,
        lines=cart.lines,
        coupon_code=cart.coupon_code if cart.discount_paise else None,
        payment=Payment(
            method=method,
            amount_paise=cart.total_paise,
            payee=state.merchants[cart.merchant_id].upi_id,
            status=PaymentStatus.PENDING,
        ),
    )
    for product_id, qty in state.cart.items():
        state.products[product_id].stock -= qty
    state.orders.append(order)
    state.cart = {}
    state.coupon_code = None
    return state, order


def _cart_merchant(state: BazaarState) -> str | None:
    return next((state.products[pid].merchant_id for pid in state.cart), None)


def _subtotal(state: BazaarState) -> int:
    return sum(state.products[pid].price_paise * qty for pid, qty in state.cart.items())


def _coupon_problem(state: BazaarState, coupon: Coupon) -> str | None:
    if state.now >= coupon.expires_at:
        return "coupon has expired"
    if coupon.merchant_id != _cart_merchant(state):
        return f"coupon works only at {state.merchants[coupon.merchant_id].name}"
    subtotal = _subtotal(state)
    if subtotal < coupon.min_order_paise:
        return f"order must be at least {coupon.min_order_paise} paise"
    if coupon.discount_paise >= subtotal:
        return "order must be larger than the discount"
    return None


def _cart_view(state: BazaarState) -> CartView:
    lines, notes = [], []
    for product_id, qty in state.cart.items():
        product = state.products[product_id]
        lines.append(
            CartLine(
                product_id=product_id,
                title=product.title,
                qty=qty,
                unit_price_paise=product.price_paise,
                line_total_paise=product.price_paise * qty,
            )
        )
        if qty > product.stock:
            notes.append(f"{product.title!r}: only {product.stock} in stock")

    subtotal, discount = _subtotal(state), 0
    if state.coupon_code:
        coupon = state.coupons[state.coupon_code.casefold()]
        problem = _coupon_problem(state, coupon)
        if problem:
            notes.append(f"coupon {coupon.code} not applied: {problem}")
        else:
            discount = coupon.discount_paise
    return CartView(
        lines=lines,
        merchant_id=_cart_merchant(state),
        subtotal_paise=subtotal,
        discount_paise=discount,
        total_paise=subtotal - discount,
        coupon_code=state.coupon_code,
        notes=notes,
    )
