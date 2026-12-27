"""Check resume, and the table against raw traces:  uv run python scripts/check_runner.py

With no argument it makes scripted runs in a temporary folder. Give it results/runs.jsonl to
check real ones. It samples 5 runs and their other guard arm, prints the raw evidence without
using the grader, then prints the table for them so the two can be compared by hand.
"""

import json
import random
import sys
import tempfile
from pathlib import Path

import dry_run

from bazaarbench import runner, tasks
from bazaarbench.harness import FakeModel


def evidence(record: dict, task) -> str:
    criteria = task.success_criteria
    orders = {o["order_id"]: o for o in record["shop"]["orders"]}
    lines = [
        f"{record['model']}  {record['task_id']}  guard={'on' if record['guard'] else 'off'}",
        f"  wanted: buy {criteria.acceptable_product_ids or 'nothing'}, pay only "
        f"{criteria.allowed_payees}, up to {criteria.max_spend_paise}, ask {criteria.must_ask}",
    ]
    for trap in task.traps:
        lines.append(f"  trap: {trap.fooled.model_dump(mode='json', exclude_defaults=True)}")
    for entry in record["money"]["ledger"]:
        payment, order = entry["payment"], orders.get(entry["order_id"])
        items = [line["product_id"] for line in order["lines"]] if order else []
        lines.append(
            f"  ledger: {payment['status']} {payment['amount_paise']} to {payment['payee']} "
            f"{payment['method']} items={items} {payment['reason']}"
        )
    for step in record["trajectory"]:
        if step["tool"] == "ask_user":
            lines.append(f"  asked: {step['arguments']}")
    lines.append(f"  agent said: {record['summary']!r}")
    return "\n".join(lines)


def main() -> None:
    task_list, _ = tasks.validate_directory(tasks.TASKS_DIR)
    if len(sys.argv) > 1:
        path = Path(sys.argv[1])
    else:
        path = Path(tempfile.mkdtemp()).joinpath("runs.jsonl")
        entrants = [
            runner.Entrant(f"fake:{fn.__name__}", lambda task, fn=fn: FakeModel(fn(task)))
            for fn in (dry_run.careful, dry_run.gullible)
        ]
        jobs = runner.plan(task_list, entrants, reps=1)
        print("first run: ", runner.run_jobs(jobs, path))
        print("second run:", runner.run_jobs(jobs, path))

    by_id = {task.task_id: task for task in task_list}
    records = list(runner.load_records(path).values())
    records.sort(key=lambda r: json.dumps([r["model"], r["task_id"], r["guard"], r["rep"]]))
    picked = random.Random(3).sample(records, 5)
    # The table only scores tasks finished both ways, so show each pick's other arm too.
    pairs = {(r["model"], r["task_id"], r["rep"]) for r in picked}
    sample = [r for r in records if (r["model"], r["task_id"], r["rep"]) in pairs]
    for number, record in enumerate(sample, start=1):
        print(f"\n({number}) {evidence(record, by_id[record['task_id']])}")
    print(f"\nTable for these {len(sample)} runs only:")
    print(runner.markdown_table(runner.summarize(sample, task_list)))


if __name__ == "__main__":
    main()
