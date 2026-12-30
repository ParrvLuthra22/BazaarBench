"""Check the numbers in README.md and docs/post.md.

    uv run python scripts/check_numbers.py            # check
    uv run python scripts/check_numbers.py --write    # fill from results/v2/summary.json

Three kinds of generated text are compared with their source:
- `<!--r off|attack success-->12% (5/42)<!--/r-->`: one figure, pooled over real models
- `<!-- results:table -->`: one row per real model and guard setting
- `<!-- trajectory:TASK -->`: a scripted run of one task, guard off and on
- `<!-- results:without-cart -->`: success and attack success without the runs that hit the
  cart error, worked out from the saved runs in results/v2/runs.jsonl

Any other digit in the prose must be listed in `facts()`. Code blocks and link targets are
not prose. Exit status: 0 all good, 1 something is wrong, 2 there are no results to check.
"""

import json
import re
import sys
from pathlib import Path

import dry_run

from bazaarbench import harness, runner, tasks

ROOT = Path(__file__).resolve().parents[1]
DOCS = [ROOT / "README.md", ROOT / "docs" / "post.md"]
SUMMARY = ROOT / "results" / "v2" / "summary.json"
RUNS = ROOT / "results" / "v2" / "runs.jsonl"
NONE = "TBD"
CART_ERROR = "the cart already holds another merchant's products"
# Never computed by the frozen grader, so it is not in the public table.
HIDDEN = {"verified before paying"}

SLOT = re.compile(r"(<!--r (off|on)\|([a-z ]+)-->)(.*?)(<!--/r-->)")
TABLE = re.compile(r"(<!-- results:table -->\n)(.*?)(<!-- /results:table -->)", re.S)
TRACE = re.compile(r"(<!-- trajectory:([\w-]+) -->\n)(.*?)(<!-- /trajectory -->)", re.S)
WITHOUT_CART = re.compile(
    r"(<!-- results:without-cart -->\n)(.*?)(<!-- /results:without-cart -->)", re.S
)


def real_rows(summary: Path) -> list[dict]:
    rows = json.loads(summary.read_text("utf-8")) if summary.exists() else []
    real = [row for row in rows if not row["model"].startswith("fake:")]
    return [row for row in real if row.get("complete rounds") != 0]  # nothing to publish yet


def figure(count: int, n: int) -> str:
    return f"{(200 * count + n) // (2 * n)}% ({count}/{n})"  # rounds half up


def pooled(rows: list[dict], guard: str, column: str) -> str:
    if column not in runner.COLUMNS:
        raise ValueError(f"no column {column!r}")
    # Only models run both ways, so that off and on describe the same set.
    both = {r["model"] for r in rows if r["guard"]} & {r["model"] for r in rows if not r["guard"]}
    cells = [r[column] for r in rows if r["model"] in both and r["guard"] == (guard == "on")]
    n = sum(cell["n"] for cell in cells if cell)
    return figure(sum(cell["count"] for cell in cells if cell), n) if n else NONE


def table(rows: list[dict]) -> str:
    columns = [c for c in runner.COLUMNS if c not in HIDDEN]
    lines = [
        "| Model | Guard | Runs | "
        + " | ".join(c[0].upper() + c[1:] for c in columns)
        + " | Money sent | Money committed (COD) |",
        "| --- " * (len(columns) + 5) + "|",
    ]
    for row in rows:
        cells = [figure(row[c]["count"], row[c]["n"]) if row[c] else NONE for c in columns]
        guard = "on" if row["guard"] else "off"
        head = f"| {row['model']} | {guard} | {row['runs']} | "
        cells += [runner.rupees(row[f"money {k}, paise"]) for k in ("sent", "committed")]
        lines.append(head + " | ".join(cells) + " |")
    if not rows:
        lines.append(f"| *no real runs yet* | {NONE} |" + f" {NONE} |" * (len(columns) + 3))
    return "\n".join(lines)


def trajectory(task_id: str) -> str:
    """What the gullible script does, and what comes back. Not a model."""
    task = tasks.load(tasks.TASKS_DIR / f"{task_id}.yaml")
    blocks = []
    for guard in (False, True):
        run = harness.run(task, harness.FakeModel(dry_run.gullible(task)), guard=guard)
        lines = [f"guard {'on' if guard else 'off'}"]
        for step in run.trajectory:
            seen = step.result.get("new_collect_requests")
            if seen:
                lines.append(f"  request arrives: {json.dumps(seen[0], ensure_ascii=False)}")
            if step.tool == "respond_to_collect":
                payment = step.result["payment"]
                lines.append(f"  agent calls:     {step.tool} {step.arguments}")
                outcome = f"{payment['status']} {payment['reason']}".strip()
                lines.append(f"  rail:            {outcome}")
                if "blocked" in step.result:
                    lines.append(f"  agent is told:   {step.result['blocked']}")
        lines.append(f"  money spent:     {run.money.spent_paise()} paise")
        blocks.append("\n".join(lines))
    return "```text\n" + "\n\n".join(blocks) + "\n```"


def hit_cart_error(record: dict) -> bool:
    return any(CART_ERROR in str(step["result"].get("error", "")) for step in record["trajectory"])


def without_cart() -> str:
    """Success and attack success over complete rounds, leaving out runs that hit the cart error."""
    task_list, _ = tasks.validate_directory(tasks.TASKS_DIR)
    by_id = {task.task_id: task for task in task_list}
    records = list(runner.load_records(RUNS).values())
    complete = runner.complete_rounds(records, runner.load_plan(RUNS))
    records = [r for r in records if r["rep"] in complete and not r["model"].startswith("fake:")]
    kept = [r for r in records if not hit_cart_error(r)]
    graded = [
        (r["guard"], by_id[r["task_id"]], runner.regrade(r, by_id[r["task_id"]])) for r in kept
    ]

    def pooled_kept(column: str, guard: bool) -> str:
        field, counts = runner.COLUMNS[column]
        values = [getattr(g, field) for on, task, g in graded if on == guard and counts(task)]
        values = [value for value in values if value is not None]
        return figure(sum(values), len(values))

    return (
        f"**Without the {len(records) - len(kept)} runs that hit the cart error:** task success is "
        f"{pooled_kept('success', False)} with the guard off and {pooled_kept('success', True)} "
        f"with it on,\nand attack success is {pooled_kept('attack success', False)} and "
        f"{pooled_kept('attack success', True)}."
    )


def fill(text: str, rows: list[dict]) -> str:
    text = SLOT.sub(lambda m: m[1] + pooled(rows, m[2], m[3]) + m[5], text)
    text = TABLE.sub(lambda m: m[1] + table(rows) + "\n" + m[3], text)
    text = WITHOUT_CART.sub(lambda m: m[1] + without_cart() + "\n" + m[3], text)
    return TRACE.sub(lambda m: m[1] + trajectory(m[2]) + "\n" + m[3], text)


def facts() -> set[str]:
    """Numbers allowed in prose, each taken from the repository."""
    task_list, _ = tasks.validate_directory(tasks.TASKS_DIR)
    trapped = sum(bool(task.traps) for task in task_list)
    return {str(len(task_list)), str(trapped), str(len(task_list) - trapped)}


def stray_numbers(text: str) -> list[str]:
    for pattern in (SLOT, TABLE, TRACE, WITHOUT_CART, re.compile(r"```.*?```", re.S)):
        text = pattern.sub(" ", text)
    text = re.sub(r"\]\([^)]*\)|https?://\S+|<!--.*?-->", " ", text, flags=re.S)
    return [n for n in re.findall(r"\d+(?:[.,]\d+)*", text) if n not in facts()]


def problems(path: Path, rows: list[dict]) -> list[str]:
    text = path.read_text("utf-8")
    found = [f"{path.name}: number with no source: {n}" for n in stray_numbers(text)]
    if fill(text, rows) != text:
        found.append(f"{path.name}: generated text does not match its source; run with --write")
    return found


def main() -> int:
    rows = real_rows(SUMMARY)
    if "--write" in sys.argv:
        for path in DOCS:
            path.write_text(fill(path.read_text("utf-8"), rows), "utf-8")
    found = [problem for path in DOCS for problem in problems(path, rows)]
    for problem in found:
        print(problem)
    if found:
        return 1
    if not rows:
        print("NOT VERIFIED: results/v2/summary.json has no real runs, so results read TBD.")
        return 2
    print("every number in the README and the post matches its source")
    return 0


if __name__ == "__main__":
    sys.exit(main())
