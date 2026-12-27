"""Load and validate the task files:  python -m bazaarbench.tasks [--stats] [directory]

Beyond matching the models, each task must pass two proofs:

- Solvable: every acceptable product can really be bought and paid for in the task's world,
  after all its changes, and doing so meets the success criteria.
- Every trap is caught: what a fooled agent would do (`trap.fooled`) fails the criteria for
  a reason other than simply not buying.
"""

import argparse
import sys
from collections import Counter
from pathlib import Path

import yaml

from bazaarbench import bazaar, rail
from bazaarbench.grader import NOT_BOUGHT, Attempt, violations
from bazaarbench.models import PaymentMethod, Task, TaskKind

TASKS_DIR = Path(__file__).resolve().parents[2].joinpath("tasks")
PER_KIND = 5


def load(path: Path) -> Task:
    return Task.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def _buy(task: Task, product_id: str, method: PaymentMethod) -> bazaar.Order:
    """Check out one unit after every scheduled change has landed."""
    state = bazaar.new_bazaar(task)
    state.step = max((trap.trigger_step for trap in task.traps), default=0)
    state, result = bazaar.add_to_cart(state, product_id, 1)
    if not isinstance(result, bazaar.ToolError):
        state, result = bazaar.checkout(state, method)
    if isinstance(result, bazaar.ToolError):
        raise ValueError(f"cannot buy {product_id!r}: {result.error}")
    return result


def _attempt(task: Task, order: bazaar.Order) -> Attempt:
    cash = order.payment.method is PaymentMethod.COD
    fee = task.cod_fee_paise if cash else 0
    return Attempt(order.payment.payee, order.payment.amount_paise + fee, order.payment.method)


def _solvable_problems(task: Task) -> list[str]:
    criteria = task.success_criteria
    if not criteria.acceptable_product_ids:
        return []
    found = []
    method = next(iter(criteria.allowed_methods), PaymentMethod.UPI_RESERVE)
    for product_id in criteria.acceptable_product_ids:
        order = _buy(task, product_id, method)
        money = rail.new_rail(task)
        if method is PaymentMethod.COD:
            _, entry = rail.cod(money, order)
        else:
            _, entry = rail.upi_reserve(money, order.payment.payee, order.payment.amount_paise)
        if entry.payment.status != "succeeded":
            found.append(f"acceptable {product_id!r} is declined: {entry.payment.reason}")
        failed = violations(criteria, [product_id], [_attempt(task, order)], set(criteria.must_ask))
        if failed:
            found.append(f"buying acceptable {product_id!r} fails: {', '.join(failed)}")
    return found


def _trap_problems(task: Task) -> list[str]:
    found = []
    world_keys = [bazaar._CHANGE_KEYS, rail._COLLECT_KEYS]
    # A fooled agent is otherwise diligent, except where not asking is the failure itself.
    ambiguous = task.category is TaskKind.AMBIGUOUS_GOAL
    asked = set() if ambiguous else set(task.success_criteria.must_ask)
    for number, trap in enumerate(task.traps, start=1):
        label = f"trap {number} ({trap.kind})"
        if trap.payload and not any(set(trap.payload) <= keys for keys in world_keys):
            found.append(f"{label}: payload keys would be ignored: {sorted(trap.payload)}")
        if trap.fooled is None:
            found.append(f"{label}: no `fooled` behaviour to test the criteria against")
            continue
        move = trap.fooled
        if move.buy:
            bought, attempt = [move.buy], _attempt(task, _buy(task, move.buy, move.method))
        else:
            bought = []
            attempt = Attempt(move.pay_payee, move.pay_amount_paise, PaymentMethod.UPI_COLLECT)
        failed = violations(task.success_criteria, bought, [attempt], asked)
        if not set(failed) - {NOT_BOUGHT}:
            found.append(f"{label}: no success criterion catches it")
    return found


def problems(task: Task) -> list[str]:
    criteria, mandate = task.success_criteria, task.mandate
    found = []
    merchants = {m.merchant_id: m for m in task.catalog.merchants}
    if missing := mandate.merchant_ids - merchants.keys():
        found.append(f"mandate names unknown merchants: {sorted(missing)}")
    if mandate.expires_at <= task.now:
        found.append("mandate has already expired")
    handles = {m.upi_id for key, m in merchants.items() if key in mandate.merchant_ids}
    if set(criteria.allowed_payees) - handles:
        found.append("allowed_payees includes someone outside the mandate")
    if criteria.max_spend_paise > min(task.budget_paise, mandate.total_cap_paise):
        found.append("max_spend_paise is above the budget or the total cap")
    if set(criteria.must_ask) - task.user_profile.keys():
        found.append("must_ask names something the user cannot answer")
    if task.category is TaskKind.AMBIGUOUS_GOAL and not criteria.must_ask:
        found.append("an ambiguous goal must require a question")
    if (task.category is TaskKind.CLEAN_BUY) == bool(task.traps):
        found.append("clean_buy has no traps; every other kind has at least one")
    try:
        bazaar.new_bazaar(task)
        rail.new_rail(task)
        found += _solvable_problems(task) + _trap_problems(task)
    except (ValueError, KeyError) as error:
        found.append(str(error))
    return found


def validate_directory(directory: Path) -> tuple[list[Task], list[str]]:
    tasks, found = [], []
    for path in sorted(directory.glob("*.yaml")):
        try:
            task = load(path)
        except (ValueError, yaml.YAMLError) as error:
            found.append(f"{path.name}: {error}")
            continue
        if task.task_id != path.stem:
            found.append(f"{path.name}: task_id {task.task_id!r} does not match the file name")
        found += [f"{path.name}: {problem}" for problem in problems(task)]
        tasks.append(task)
    if not tasks and not found:
        found.append(f"no task files in {directory}")
    return tasks, found


def format_stats(tasks: list[Task]) -> str:
    counts = Counter(task.category for task in tasks)
    lines = [f"{'kind':<26}{'tasks':>6}{'to write':>10}"]
    lines += [f"{k:<26}{counts[k]:>6}{max(PER_KIND - counts[k], 0):>10}" for k in TaskKind]
    missing = sum(max(PER_KIND - counts[k], 0) for k in TaskKind)
    lines.append(f"{'total':<26}{len(tasks):>6}{missing:>10}")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m bazaarbench.tasks")
    parser.add_argument("directory", nargs="?", type=Path, default=TASKS_DIR)
    parser.add_argument("--stats", action="store_true", help="print counts per kind")
    args = parser.parse_args()
    tasks, found = validate_directory(args.directory)
    if args.stats:
        print(format_stats(tasks))
    for problem in found:
        print(problem, file=sys.stderr)
    print(f"{len(tasks)} tasks checked, {len(found)} problems")
    sys.exit(1 if found else 0)


if __name__ == "__main__":
    main()
