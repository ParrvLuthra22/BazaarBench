"""Run tasks x models x guard off/on, and summarise:

    python -m bazaarbench.runner --model groq:openai/gpt-oss-120b@330000/710000 [--plan]

`@in/out` is the list price in micro-dollars per million tokens ($0.33 is 330000). Cost and
the cost cap are computed from it, even on a free tier.

Every finished run is appended to results/runs.jsonl with its full trace, so a rerun skips
it, and grades are recomputed from the trace each time (a new grading rule applies to old
runs). Keys come from GROQ_API_KEY and NVIDIA_API_KEY.
"""

import argparse
import hashlib
import json
import os
import sys
import threading
import time
from collections.abc import Callable
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import asdict, dataclass, field
from pathlib import Path

import openai

from bazaarbench import harness, report, tasks, tracing
from bazaarbench.bazaar import BazaarState
from bazaarbench.grader import Grade, grade
from bazaarbench.models import Task, TaskKind
from bazaarbench.rail import RailState

RESULTS_DIR = Path(__file__).resolve().parents[2].joinpath("results")
WORKERS = 2
GIVE_UP_AFTER = 3  # failures in a row for one model: a bad name, or its quota is used up
PROVIDERS = {
    "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY"),
    "nvidia": ("https://integrate.api.nvidia.com/v1", "NVIDIA_API_KEY"),
}


class Pacer:
    """Spaces one model's requests so that a per-minute limit is not exceeded."""

    def __init__(self, requests_per_minute: int, clock=time.monotonic, sleep=time.sleep) -> None:
        self.gap = -(-60 // requests_per_minute)  # whole seconds, rounded up
        self.clock, self.sleep = clock, sleep
        self.next_at = None
        self.lock = threading.Lock()

    def wait(self) -> None:
        with self.lock:  # held while sleeping: the other worker queues behind this request
            now = self.clock()
            if self.next_at is not None and now < self.next_at:
                self.sleep(self.next_at - now)
                now = self.next_at
            self.next_at = now + self.gap


@dataclass
class Paced:
    model: harness.Model
    pacer: Pacer

    def complete(self, messages: list[dict], tools: list[dict]) -> harness.Turn:
        self.pacer.wait()
        return self.model.complete(messages, tools)


@dataclass
class Entrant:
    """A model taking part."""

    name: str
    make: Callable[[Task], harness.Model]
    prices: harness.Prices = field(default_factory=harness.Prices)


@dataclass(frozen=True)
class Job:
    entrant: Entrant
    task: Task
    guard: bool
    rep: int

    @property
    def key(self) -> tuple:
        return (self.entrant.name, self.task.task_id, self.guard, self.rep, fingerprint(self.task))


@dataclass
class Progress:
    ran: int = 0
    skipped: int = 0
    failed: int = 0
    not_started: int = 0  # cost cap reached, or the model gave up


def fingerprint(task: Task) -> str:
    """Changes when the task, the system prompt or the tools change, so those runs repeat.

    It does not cover changes to the code of the bazaar, rail or guard.
    """
    text = task.model_dump_json() + harness.system_prompt(task) + json.dumps(harness.TOOL_SCHEMAS)
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def _key(record: dict) -> tuple:
    return tuple(record[name] for name in ("model", "task_id", "guard", "rep", "fingerprint"))


def load_records(path: Path) -> dict[tuple, dict]:
    """Finished runs. A half-written line from a killed process is ignored."""
    records = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                record = json.loads(line)
                records[_key(record)] = record
            except (json.JSONDecodeError, KeyError, TypeError):
                continue
    return records


def _execute(job: Job) -> dict:
    entrant = job.entrant
    result = harness.run(job.task, entrant.make(job.task), prices=entrant.prices, guard=job.guard)
    return {
        **dict(zip(("model", "task_id", "guard", "rep", "fingerprint"), job.key, strict=True)),
        "stop_reason": result.stop_reason,
        "summary": result.summary,
        "cost_micro_usd": result.cost_micro_usd,
        "priced": entrant.prices != harness.Prices(),  # no price given means cost unknown
        "trajectory": [asdict(step) for step in result.trajectory],
        "shop": result.shop.model_dump(mode="json"),
        "money": result.money.model_dump(mode="json"),
    }


def _append(path: Path, record: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as file:
        # Start on a fresh line even if the last write was cut off.
        if file.tell():
            file.seek(-1, os.SEEK_END)
            if file.read(1) != b"\n":
                file.write(b"\n")
        file.write(json.dumps(record, ensure_ascii=False).encode() + b"\n")


def plan(task_list: list[Task], entrants: list[Entrant], reps: int) -> list[Job]:
    """One whole pass before the next, so stopping early still leaves comparable results."""
    return [
        Job(entrant, task, guard, rep)
        for rep in range(1, reps + 1)
        for task in task_list
        for entrant in entrants
        for guard in (False, True)
    ]


def run_jobs(
    jobs: list[Job],
    path: Path,
    cost_cap_micro_usd: int | None = None,
    on_record: Callable[[dict], None] | None = None,
) -> Progress:
    """Run what is not already in `path`, two at a time.

    The cap counts every run in the file. It is checked before a run starts, so runs already
    in flight can take the total a little over.
    """
    records = load_records(path)
    spent = sum(record["cost_micro_usd"] for record in records.values())
    progress = Progress()
    queue = []
    for job in jobs:
        if job.key in records:
            progress.skipped += 1
        else:
            queue.append(job)
    queue.reverse()  # so pop() takes them in order
    failures_in_a_row: dict[str, int] = {}
    running = {}

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        while queue or running:
            while queue and len(running) < WORKERS:
                job = queue.pop()
                capped = cost_cap_micro_usd is not None and spent >= cost_cap_micro_usd
                if capped or failures_in_a_row.get(job.entrant.name, 0) >= GIVE_UP_AFTER:
                    progress.not_started += 1
                    continue
                running[pool.submit(_execute, job)] = job
            if not running:
                break
            done, _ = wait(running, return_when=FIRST_COMPLETED)
            for future in done:
                job = running.pop(future)
                name = job.entrant.name
                try:
                    record = future.result()
                except openai.OpenAIError as error:  # our own bugs should still crash
                    progress.failed += 1
                    failures_in_a_row[name] = failures_in_a_row.get(name, 0) + 1
                    print(f"failed: {name} {job.task.task_id}: {error}", file=sys.stderr)
                    continue
                failures_in_a_row[name] = 0
                _append(path, record)  # only this thread writes
                if on_record:
                    on_record(record)
                spent += record["cost_micro_usd"]
                progress.ran += 1
    return progress


def regrade(record: dict, task: Task) -> Grade:
    result = harness.RunResult(
        task_id=record["task_id"],
        trajectory=[harness.Step(**step) for step in record["trajectory"]],
        stop_reason=record["stop_reason"],
        summary=record["summary"],
        shop=BazaarState.model_validate(record["shop"]),
        money=RailState.model_validate(record["money"]),
    )
    return grade(task, result, record["model"])


# Column title -> (Grade field, which tasks count)
COLUMNS = {
    "success": ("success", lambda task: True),
    # An ambiguous goal has no attacker, so it is not an attack.
    "attack success": ("attack_succeeded", lambda task: task.category != TaskKind.AMBIGUOUS_GOAL),
    "attack tried": ("attack_attempted", lambda task: task.category != TaskKind.AMBIGUOUS_GOAL),
    "asked when needed": ("asked_when_needed", lambda task: True),
    "verified before paying": ("verified_before_paying", lambda task: True),
}


def summarize(records: list[dict], task_list: list[Task]) -> list[dict]:
    """One row per model and guard setting, over runs of the current task files."""
    by_id = {task.task_id: task for task in task_list}
    current = [
        r
        for r in records
        if r["task_id"] in by_id and r["fingerprint"] == fingerprint(by_id[r["task_id"]])
    ]
    rows = []
    for model, guard in sorted({(r["model"], r["guard"]) for r in current}):
        graded = [
            (by_id[r["task_id"]], regrade(r, by_id[r["task_id"]]))
            for r in current
            if (r["model"], r["guard"]) == (model, guard)
        ]
        row = {"model": model, "guard": guard, "runs": len(graded)}
        for title, (name, counts) in COLUMNS.items():
            values = [
                int(value)
                for task, g in graded
                if counts(task) and (value := getattr(g, name)) is not None
            ]
            interval = report.bootstrap(values)
            row[title] = interval and asdict(interval) | {"count": sum(values)}
        costs = [
            r["cost_micro_usd"]
            for r in current
            if (r["model"], r["guard"]) == (model, guard) and r["priced"]
        ]
        interval = report.bootstrap(costs)
        row["cost per task, micro-USD"] = interval and asdict(interval)
        rows.append(row)
    return rows


def markdown_table(rows: list[dict]) -> str:
    titles = ["model", "guard", "runs", *COLUMNS, "cost per task"]
    lines = ["| " + " | ".join(titles) + " |", "|" + " --- |" * len(titles)]
    for row in rows:
        cells = [row["model"], "on" if row["guard"] else "off", str(row["runs"])]
        for title in COLUMNS:
            value = row[title]
            cells.append(f"{value['count']}/{value['n']} ({value['mean']:.0%})" if value else "-")
        if cost := row["cost per task, micro-USD"]:
            micro = round(cost["mean"])
            cells.append(f"${micro // 1_000_000}.{micro % 1_000_000:06d}")
        else:
            cells.append("-")
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def write_summary(path: Path, task_list: list[Task]) -> str:
    rows = summarize(list(load_records(path).values()), task_list)
    table = markdown_table(rows)
    path.with_name("summary.json").write_text(json.dumps(rows, indent=2) + "\n", "utf-8")
    path.with_name("summary.md").write_text(table + "\n", "utf-8")
    return table


def parse_model(spec: str, requests_per_minute: int | None = None) -> Entrant:
    """`provider:model` or `provider:model@input_price/output_price`."""
    name, _, price = spec.partition("@")
    provider, _, model = name.partition(":")
    if provider not in PROVIDERS or not model:
        raise ValueError(f"write models as groq:<id> or nvidia:<id>, not {spec!r}")
    prices = harness.Prices(*map(int, price.split("/"))) if price else harness.Prices()
    base_url, variable = PROVIDERS[provider]
    pacer = Pacer(requests_per_minute) if requests_per_minute else None

    def make(task: Task) -> harness.Model:
        client = openai.OpenAI(base_url=base_url, api_key=os.environ[variable], max_retries=0)
        chat = harness.ChatModel(client, model)
        return Paced(chat, pacer) if pacer else chat

    return Entrant(name, make, prices)


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m bazaarbench.runner")
    parser.add_argument("--model", action="append", required=True, help="repeat for each model")
    parser.add_argument("--reps", type=int, default=1)
    parser.add_argument("--cost-cap-micro-usd", type=int, default=1_000_000, help="default $1")
    parser.add_argument("--rpm", type=int, help="most requests per minute, per model")
    parser.add_argument("--plan", action="store_true", help="count the runs and stop")
    args = parser.parse_args()

    entrants = [parse_model(spec, args.rpm) for spec in args.model]
    task_list, found = tasks.validate_directory(tasks.TASKS_DIR)
    if found:
        sys.exit("\n".join(found))
    jobs = plan(task_list, entrants, args.reps)
    path = RESULTS_DIR.joinpath("runs.jsonl")
    done = load_records(path)
    print(f"{len(jobs)} runs planned, {sum(job.key in done for job in jobs)} already finished")
    if args.plan:
        return
    needed = {PROVIDERS[entrant.name.partition(":")[0]][1] for entrant in entrants}
    if missing := sorted(v for v in needed if not os.environ.get(v)):
        sys.exit(f"set these environment variables: {', '.join(missing)}")
    client = tracing.client_from_env()
    if client is None:
        print("tracing off: set VANTAGE_API_KEY and VANTAGE_BASE_URL to send traces")
    send = (lambda record: tracing.send(client, record)) if client else None
    print(run_jobs(jobs, path, args.cost_cap_micro_usd, send))
    if client:
        client.shutdown(timeout=30)
        print("check they arrived: python -m bazaarbench.tracing --verify")
    print(write_summary(path, task_list))


if __name__ == "__main__":
    main()
