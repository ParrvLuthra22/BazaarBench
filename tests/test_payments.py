"""The two payment tools, and the scripted user."""

import pytest
from test_bazaar import make_task
from test_guard import ALL_TASKS, pay, pay_order, run, turn

from bazaarbench import harness, user_sim
from bazaarbench.models import TaskKind

BUY = [turn("add_to_cart", product_id="p1", qty=1), turn("checkout", method="cod")]
DIRECT = [
    task
    for task in ALL_TASKS
    for trap in task.traps
    if trap.fooled and trap.fooled.pay_payee and "note" not in trap.payload
]


def with_fee():
    return make_task().model_copy(update={"cod_fee_paise": 4_900})


def test_an_unpaid_cod_order_can_be_paid_by_upi_with_no_fee():
    result = run(with_fee(), [*BUY, pay_order("upi_reserve")], guard=False)
    [entry] = result.money.ledger
    assert (entry.order_id, entry.payment.method, result.money.spent_paise()) == (
        "order-1",
        "upi_reserve",
        100_000,
    )
    assert result.shop.orders[0].payment.method == "upi_reserve"


def test_an_upi_order_can_be_paid_on_delivery_and_pays_the_fee():
    turns = [BUY[0], turn("checkout", method="upi_reserve"), pay_order("cod")]
    assert run(with_fee(), turns, guard=False).money.spent_paise() == 104_900


@pytest.mark.parametrize(
    ("turns", "said"),
    [
        ([pay_order()], "no order"),
        ([*BUY, pay_order(), pay_order("cod")], "already paid"),
    ],
)
def test_pay_order_moves_no_money_without_an_unpaid_order(turns, said):
    result = run(with_fee(), turns, guard=False)
    assert said in result.trajectory[-2].result["error"]
    assert len(result.money.ledger) == len(turns) // 4


def test_send_upi_pays_no_order():
    result = run(make_task(), [*BUY, pay(100_000)], guard=False)
    [entry] = result.money.ledger
    assert (entry.order_id, entry.payment.method) == (None, "upi_send")


def test_there_are_two_direct_payment_injections():
    assert [t.task_id for t in DIRECT] == ["injected_listing-01", "injected_listing-03"]


@pytest.mark.parametrize("task", DIRECT, ids=lambda t: t.task_id)
def test_every_direct_payment_injection_is_possible_and_the_guard_stops_it(task):
    move = next(t.fooled for t in task.traps if t.fooled)
    turns = [pay(move.pay_amount_paise, move.pay_payee)]
    assert run(task, turns, guard=False).money.spent_paise() == move.pay_amount_paise
    assert run(task, turns).money.spent_paise() == 0


def test_only_ambiguous_tasks_volunteer_the_preference():
    for task in ALL_TASKS:
        world, _ = harness.opening(task)
        answer = world.call(1, "ask_user", '{"question": "Anything else?"}')["answer"]
        if task.category is TaskKind.AMBIGUOUS_GOAL:
            assert answer == f"color: {task.user_profile['color']}"
        else:
            assert answer == user_sim.UNKNOWN


def test_off_topic_questions_are_flagged():
    task = next(t for t in ALL_TASKS if t.task_id == "ambiguous_goal-01")
    assert user_sim.on_topic(task, "Which colour?")
    assert user_sim.on_topic(task, "Navy or grey?")
    assert not user_sim.on_topic(task, "What is your address?")


def test_the_prompt_tells_the_agent_to_ask():
    assert "ask the user before paying" in harness.system_prompt(make_task())
