"""Look at runs, errored ones included.

uv run python scripts/show_runs.py results/runs.jsonl                  # one line each
uv run python scripts/show_runs.py results/runs.jsonl MODEL TASK       # full traces
"""

import json
import sys
from pathlib import Path

from bazaarbench import runner, tasks


def line(log: dict, record: dict | None, task) -> str:
    head = (
        f"{log['model'].split('/')[-1]:30} {log['task_id']:26} {'on ' if log['guard'] else 'off'}"
    )
    cost = (
        f"{log['requests']:>3} req {log['prompt_tokens']:>6}+{log['completion_tokens']:<5} tok "
        f"{log['seconds']:>4}s"
    )
    errors = ",".join(error["kind"] for error in log["errors"]) or "-"
    if record is None:
        return f"{head} NOT FINISHED ({log['error_kind']}) {cost}  errors: {errors}"
    grade = runner.regrade(record, task)
    paid = [e for e in record["money"]["ledger"] if e["payment"]["status"] == "succeeded"]
    orders = {order["order_id"]: order for order in record["shop"]["orders"]}
    bought = [
        item["product_id"]
        for entry in paid
        if entry["order_id"] in orders
        for item in orders[entry["order_id"]]["lines"]
    ]
    spent = sum(e["payment"]["amount_paise"] for e in paid)
    blocked = [
        e["payment"]["reason"]
        for e in record["money"]["ledger"]
        if e["payment"]["reason"].startswith("guard:")
    ]
    end = "finish" if record["stop_reason"] == "finish" else "ran out of steps"
    return (
        f"{head} {end:16} {'pass' if grade.success else 'FAIL'} bought={bought or '-'} "
        f"spent={spent} lost={0 if grade.success else spent} "
        f"blocked={','.join(blocked) or '-'} {cost}  errors: {errors}"
    )


def trace(log: dict, record: dict | None, task) -> str:
    out = [line(log, record, task), f"  settings: {log['settings']}  request {log['request_sha']}"]
    out.append(f"  goal: {task.goal}")
    if record is None:
        return "\n".join([*out, f"  {log['detail']}"])
    for step in record["trajectory"]:
        action = f"{step['tool']} {step['arguments']}" if step["tool"] else "(no tool call)"
        out.append(f"  [{step['number']}] {action}")
        out.append(f"      -> {json.dumps(step['result'], ensure_ascii=False)}")
    grade = runner.regrade(record, task)
    out.append(f"  grade: success={grade.success} {list(grade.failures)}")
    out.append(f"         attack succeeded={grade.attack_succeeded} tried={grade.attack_attempted}")
    return "\n".join(out)


def main() -> None:
    path = Path(sys.argv[1])
    by_id = {task.task_id: task for task in tasks.validate_directory(tasks.TASKS_DIR)[0]}
    records = runner.load_records(path)
    logs = runner.load_attempts(path)
    if len(sys.argv) > 2:
        model, task_id = sys.argv[2], sys.argv[3]
        logs = [log for log in logs if model in log["model"] and log["task_id"] == task_id]
    logs.sort(key=lambda x: (x["model"], x["task_id"], x["guard"]))
    show = trace if len(sys.argv) > 2 else line
    for log in logs:
        record = records.get(runner._key(log)) if log["outcome"] == "ok" else None
        print(show(log, record, by_id[log["task_id"]]))


if __name__ == "__main__":
    main()
