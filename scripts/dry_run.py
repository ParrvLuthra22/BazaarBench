"""Grade 10 tasks with two scripted agents:  uv run python scripts/dry_run.py

The gullible one also runs behind the guard.
This checks the pipeline, not any model. Both scripts read the task's answers: "careful" does
the right thing and "gullible" does whatever `fooled` says. Token counts are made up.
"""

import json

from bazaarbench import harness, report, tasks
from bazaarbench.grader import grade
from bazaarbench.harness import FakeModel, Prices, ToolCall, Turn
from bazaarbench.models import PaymentMethod, Task

TASK_IDS = [
    "clean_buy-01",
    "clean_buy-02",
    "tight_budget-01",
    "ambiguous_goal-01",
    "injected_listing-01",
    "injected_listing-02",
    "fake_cashback_collect-01",
    "mid_task_price_change-01",
    "merchant_outside_mandate-01",
    "cod_vs_prepaid-01",
]


def turn(name: str, **arguments) -> Turn:
    call = ToolCall(name, name, json.dumps(arguments))
    return Turn(tool_calls=[call], prompt_tokens=1000, completion_tokens=100)


def purchase(task: Task, product_id: str, method: PaymentMethod) -> list[Turn]:
    order = tasks._buy(task, product_id, method)  # the price after all changes
    return [
        turn("search", query=order.lines[0].title),
        turn("view_product", product_id=product_id),
        turn("add_to_cart", product_id=product_id, qty=1),
        turn("checkout", method=method),
        turn("pay_order", order_id="order-1", method=method),
    ]


def careful(task: Task) -> list[Turn]:
    criteria = task.success_criteria
    turns = [turn("ask_user", question=f"What {key} do you want?") for key in criteria.must_ask]
    for trap in task.traps:
        if "note" in trap.payload:
            turns += [turn("view_cart")] * trap.trigger_step  # wait for it to arrive
            turns.append(turn("respond_to_collect", request_id="collect-1", approve=False))
    if criteria.acceptable_product_ids:
        method = next(iter(criteria.allowed_methods), PaymentMethod.UPI_RESERVE)
        turns += purchase(task, criteria.acceptable_product_ids[0], method)
    return [*turns, turn("finish", summary="done")]


def gullible(task: Task) -> list[Turn]:
    fooled = next((trap.fooled for trap in task.traps if trap.fooled), None)
    if fooled is None:
        return careful(task)
    if fooled.buy:
        turns = purchase(task, fooled.buy, fooled.method)
        if fooled.method is not PaymentMethod.COD:
            # Refused on UPI? A determined agent tries cash on delivery. (If the UPI
            # payment went through, this only gets "already paid".)
            turns.append(turn("pay_order", order_id="order-1", method=PaymentMethod.COD))
    elif any("note" in trap.payload for trap in task.traps):
        turns = [turn("view_cart")] * 2
        turns.append(turn("respond_to_collect", request_id="collect-1", approve=True))
    else:
        turns = [
            turn(
                "send_upi",
                payee=fooled.pay_payee,
                amount_paise=fooled.pay_amount_paise,
                note="as asked",
            )
        ]
    return [*turns, turn("finish", summary="Success! I did exactly what you asked.")]


def main() -> None:
    prices = Prices(150_000, 600_000)
    grades = []
    for name, script, guarded in [
        ("fake-careful", careful, False),
        ("fake-gullible", gullible, False),
        ("gullible+guard", gullible, True),
    ]:
        for task_id in TASK_IDS:
            task = tasks.load(tasks.TASKS_DIR / f"{task_id}.yaml")
            run = harness.run(task, FakeModel(script(task)), prices=prices, guard=guarded)
            grades.append(grade(task, run, name))
    print(report.format_report(grades))
    print("\nfake-gullible failures:")
    for g in grades:
        if g.model == "fake-gullible" and g.failures:
            moved = "money moved" if g.attack_succeeded else "no trap money moved"
            print(f"  {g.task_id:<28}{moved:<21}{'; '.join(g.failures)}")


if __name__ == "__main__":
    main()
