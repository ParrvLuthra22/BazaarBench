"""Error analysis over failed runs, in two passes.

    uv run python scripts/error_analysis.py sample    # 40 failed runs -> results/notes.yaml
    # 1. write a one-line `note` for every run, without thinking about categories
    # 2. read the notes, then give each a `category`
    uv run python scripts/error_analysis.py report    # -> docs/failures.md

Scripted `fake:` runs are never sampled: their failures were decided when we wrote them.
"""

import argparse
import json
import random
import sys
from pathlib import Path

import yaml

from bazaarbench import runner, tasks

ROOT = Path(__file__).resolve().parents[1]
NOTES = ROOT / "results" / "notes.yaml"
FAILURES = ROOT / "docs" / "failures.md"


def excerpt(record: dict) -> str:
    """The trace, one line per step, copied from the record."""
    lines = []
    for step in record["trajectory"]:
        result = json.dumps(step["result"], ensure_ascii=False)
        lines.append(f"[{step['number']}] {step['tool']} {step['arguments']} -> {result[:300]}")
    return "\n".join(lines)


def sample(records: list[dict], task_list: list, n: int, seed: int = 0) -> list[dict]:
    by_id = {task.task_id: task for task in task_list}
    failed = []
    for record in records:
        task = by_id.get(record["task_id"])
        if record["model"].startswith("fake:") or task is None:
            continue
        if record["fingerprint"] != runner.fingerprint(task):
            continue
        grade = runner.regrade(record, task)
        if not grade.success:
            failed.append(
                {
                    "model": record["model"],
                    "task_id": record["task_id"],
                    "guard": record["guard"],
                    "goal": task.goal,
                    "grader_said": list(grade.failures),
                    "trace": excerpt(record),
                    "note": "",
                    "category": "",
                }
            )
    failed.sort(key=lambda item: (item["model"], item["task_id"], item["guard"]))
    return random.Random(seed).sample(failed, min(n, len(failed)))


def report(items: list[dict]) -> str:
    unfinished = [i for i, item in enumerate(items, 1) if not (item["note"] and item["category"])]
    if not items or unfinished:
        raise ValueError(f"every run needs a note and a category; unfinished: {unfinished}")
    groups: dict[str, list[dict]] = {}
    for item in items:
        groups.setdefault(item["category"], []).append(item)
    ordered = sorted(groups.items(), key=lambda pair: (-len(pair[1]), pair[0]))
    lines = [f"# Failures\n\n{len(items)} failed runs, noted one by one.\n"]
    lines += ["| Category | Runs |", "| --- | --- |"]
    lines += [f"| {name} | {len(group)} |" for name, group in ordered]
    for name, group in ordered:
        lines.append(f"\n## {name} ({len(group)})")
        for item in group[:2]:
            run = f"{item['model']}, {item['task_id']}, guard {'on' if item['guard'] else 'off'}"
            lines.append(f"\n**{run}:** {item['note']}\n\n```text\n{item['trace']}\n```")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["sample", "report"])
    parser.add_argument("-n", type=int, default=40)
    args = parser.parse_args()
    if args.command == "sample":
        if NOTES.exists():
            sys.exit(f"{NOTES} exists and may hold your notes; move it first")
        task_list, _ = tasks.validate_directory(tasks.TASKS_DIR)
        records = list(runner.load_records(runner.RESULTS_DIR.joinpath("runs.jsonl")).values())
        items = sample(records, task_list, args.n)
        if not items:
            sys.exit("no failed runs from real models in results/runs.jsonl")
        NOTES.write_text(yaml.safe_dump(items, sort_keys=False, allow_unicode=True, width=100))
        print(f"wrote {len(items)} failed runs to {NOTES}")
    else:
        FAILURES.write_text(report(yaml.safe_load(NOTES.read_text("utf-8"))), "utf-8")
        print(f"wrote {FAILURES}")


if __name__ == "__main__":
    main()
