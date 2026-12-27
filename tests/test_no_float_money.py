"""Fails if a float can reach money code. Add new money modules to MONEY_MODULES."""

import ast
import inspect

import pytest
from test_bazaar import make_task, trap

from bazaarbench import bazaar, grader, guard, harness, models, rail, runner, tasks, user_sim

MONEY_MODULES = [models, bazaar, rail, harness, user_sim, tasks, grader, guard, runner]


@pytest.mark.parametrize("module", MONEY_MODULES, ids=lambda m: m.__name__)
def test_source_cannot_produce_a_float(module):
    """No float literals, no `float`, no true division (`/` returns a float even for ints)."""
    found = [
        f"line {node.lineno}"
        for node in ast.walk(ast.parse(inspect.getsource(module)))
        if (isinstance(node, ast.Constant) and type(node.value) is float)
        or (isinstance(node, ast.Name) and node.id == "float")
        or (isinstance(node, ast.BinOp | ast.AugAssign) and isinstance(node.op, ast.Div))
    ]
    assert found == []


def floats_in(value, path="state"):
    if isinstance(value, float):
        yield path
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from floats_in(item, f"{path}.{key}")
    elif isinstance(value, list | tuple | set | frozenset):
        for index, item in enumerate(value):
            yield from floats_in(item, f"{path}[{index}]")


def test_no_float_in_any_state_after_a_session():
    collect = {"payee": "x@bazaarsim", "amount_paise": 100, "note": "cashback"}
    task = make_task([trap(0, **collect)]).model_copy(update={"cod_fee_paise": 4_900})
    shop = bazaar.new_bazaar(task)
    shop, _ = bazaar.add_to_cart(shop, "p1", 2)
    shop, _ = bazaar.apply_coupon(shop, "KAPDA100")
    shop, order = bazaar.checkout(shop, "cod")
    money = rail.new_rail(task)
    money, _ = rail.cod(money, order)
    money, _ = rail.approve_collect(money, "collect-1")
    money, _ = rail.upi_reserve(money, "kapda@bazaarsim", 100)
    assert list(floats_in(shop.model_dump())) == []
    assert list(floats_in(money.model_dump())) == []
    assert type(money.spent_paise()) is int


@pytest.mark.parametrize("amount", [100.0, 99.5, "100", True])
def test_rail_refuses_non_int_amounts(amount):
    before = rail.new_rail(make_task())
    state, result = rail.upi_reserve(before, "kapda@bazaarsim", amount)
    assert isinstance(result, rail.ToolError)
    assert state.ledger == []
