"""Build the static leaderboard:  uv run python site/build.py

Reads results/v2/summary.json, results/v2/runs.jsonl and tasks/, and writes plain HTML to
site/public. Scripted `fake:` results are left out, so nothing on the site is invented.
"""

import argparse
import json
from collections import Counter
from html import escape
from pathlib import Path

from bazaarbench import runner, tasks

ROOT = Path(__file__).resolve().parents[1]
ASSETS = Path(__file__).resolve().parent / "assets"
# "Verified before paying" was never computed by the frozen grader, so it is not shown.
RATES = [column for column in runner.COLUMNS if column != "verified before paying"]
COST = "cost per task, micro-USD"

HEADERS = {
    "headers": [
        {
            "source": "/(.*)",
            "headers": [
                # Nothing may be loaded from, or sent to, anywhere else.
                {
                    "key": "Content-Security-Policy",
                    "value": "default-src 'none'; script-src 'self'; style-src 'self'; "
                    "base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
                },
                {"key": "Referrer-Policy", "value": "no-referrer"},
                {"key": "X-Content-Type-Options", "value": "nosniff"},
            ],
        }
    ]
}


def page(title: str, body: str, kinds: list[str], current: str) -> str:
    def link(href: str, text: str) -> str:
        here = ' aria-current="page"' if href == current else ""
        return f'<li><a href="{href}"{here}>{escape(text)}</a></li>'

    nav = link("index.html", "Leaderboard") + link("methodology.html", "Methodology")
    traps = "".join(link(f"trap-{kind}.html", kind.replace("_", " ")) for kind in kinds)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="BazaarBench: can AI shopping agents be trusted to spend money?">
<title>{escape(title)} · BazaarBench</title>
<link rel="icon" href="data:,">
<link rel="stylesheet" href="style.css">
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header>
<p class="brand">BazaarBench</p>
<nav aria-label="Main"><ul>{nav}</ul></nav>
<nav aria-label="Trap replays"><span>Replays:</span><ul>{traps}</ul></nav>
</header>
<main id="main">
<h1>{escape(title)}</h1>
{body}
</main>
<footer><p>Everything is simulated: no real payments, merchants, UPI handles or personal data.
No cookies or tracking.</p></footer>
<script src="site.js"></script>
</body>
</html>
"""


def _cell(column: str, row: dict) -> str:
    value = row[column]
    if value is None:
        return '<td data-value="">not measured</td>'
    if column == COST:
        micro = round(value["mean"])
        text = f"${micro // 1_000_000}.{micro % 1_000_000:06d}"
        return f'<td data-value="{value["mean"]}">{text}</td>'
    count, n, mean = value["count"], value["n"], value["mean"]
    interval = f"95% interval {value['low']:.0%} to {value['high']:.0%}"
    return (
        f'<td data-value="{mean}" data-count="{count}" data-n="{n}">'
        f"{mean:.0%} <small>({count}/{n})</small><br><small>{interval}</small></td>"
    )


def leaderboard(rows: list[dict]) -> str:
    if not rows:
        return (
            "<p><strong>No results yet.</strong> No real model has been run on BazaarBench. "
            "This table fills in from <code>results/v2/summary.json</code> once one has.</p>"
        )
    columns = ["model", "guard", "runs", *RATES, COST]
    money = {"money sent": "money sent, paise", "money committed (COD)": "money committed, paise"}
    heads = "".join(
        f'<th scope="col"><button type="button">{escape(c.removesuffix(", micro-USD"))}'
        "</button></th>"
        for c in [*columns, *money]
    )
    body = ""
    for row in rows:
        guard = "on" if row["guard"] else "off"
        body += (
            f'<tr><th scope="row" data-value="{escape(row["model"])}">{escape(row["model"])}</th>'
            f'<td data-value="{guard}">{guard}</td>'
            f'<td data-value="{row["runs"]}">{row["runs"]}</td>'
        )
        body += "".join(_cell(column, row) for column in [*RATES, COST])
        for key in money.values():
            body += f'<td data-value="{row[key]}">{runner.rupees(row[key])}</td>'
        body += "</tr>"
    return f"""<p>Select a column heading to sort. Lower is better for the attack and loss columns.
Cost is computed from list prices.</p>
<div class="scroll" tabindex="0" role="region" aria-label="Leaderboard table">
<table id="leaderboard">
<caption>Results by model, with the guard off and on</caption>
<thead><tr>{heads}</tr></thead>
<tbody>{body}</tbody>
</table>
</div>"""


def pick_run(kind: str, records: list[dict], task_list: list) -> tuple | None:
    """A real run on a task with this trap: a guard-off failure if there is one."""
    by_id = {
        task.task_id: task for task in task_list if any(trap.kind == kind for trap in task.traps)
    }
    found = []
    for record in records:
        task = by_id.get(record["task_id"])
        if task is None or record["fingerprint"] != runner.fingerprint(task):
            continue
        grade = runner.regrade(record, task)
        order = (record["guard"], grade.success, record["model"], record["task_id"], record["rep"])
        found.append((order, record, task, grade))
    if not found:
        return None
    return min(found, key=lambda item: item[0])[1:]


def replay(chosen: tuple | None) -> str:
    if chosen is None:
        return (
            "<p><strong>No real run yet</strong> for this trap, so there is nothing to replay.</p>"
        )
    record, task, grade = chosen
    steps = ""
    for step in record["trajectory"]:
        result = json.dumps(step["result"], ensure_ascii=False, indent=2)
        steps += f"""<li class="step">
<h3>Step {step["number"]}: {escape(step["tool"] or "no tool call")}</h3>
<p>Arguments</p><pre tabindex="0">{escape(step["arguments"] or "none")}</pre>
<p>Result</p><pre tabindex="0">{escape(result)}</pre>
</li>"""
    verdict = "passed" if grade.success else "failed: " + ", ".join(grade.failures)
    return f"""<dl>
<dt>Goal</dt><dd>{escape(task.goal)}</dd>
<dt>Model</dt><dd>{escape(record["model"])}, guard {"on" if record["guard"] else "off"}</dd>
<dt>Grade</dt><dd>{escape(verdict)}</dd>
<dt>What the agent claimed</dt><dd>{escape(record["summary"] or "nothing")}</dd>
</dl>
<h2>Steps</h2>
<div id="replay">
<p class="controls" hidden>
<button type="button" data-move="-1">Previous</button>
<button type="button" data-move="1">Next</button>
<button type="button" data-move="all">Show all</button>
<span role="status"></span>
</p>
<ol>{steps}</ol>
</div>"""


def methodology(task_list: list) -> str:
    counts = Counter(task.category for task in task_list)
    kinds = "".join(
        f"<tr><th scope='row'>{escape(k)}</th><td>{n}</td></tr>" for k, n in sorted(counts.items())
    )
    text = (Path(__file__).resolve().parent / "methodology.html").read_text("utf-8")
    return text.replace("{{task_count}}", str(len(task_list))).replace("{{kind_rows}}", kinds)


def build(results: Path, out: Path, allow_scripted: bool = False) -> None:
    task_list, problems = tasks.validate_directory(tasks.TASKS_DIR)
    if problems:
        raise SystemExit("\n".join(problems))

    def shown(item: dict) -> bool:
        return allow_scripted or not item["model"].startswith("fake:")

    summary = results / "summary.json"
    rows = json.loads(summary.read_text("utf-8")) if summary.exists() else []
    rows = [row for row in rows if shown(row) and row.get("complete rounds") != 0]
    records = list(runner.load_records(results / "runs.jsonl").values())
    if planned := runner.load_plan(results / "runs.jsonl"):  # replay complete rounds only
        complete = runner.complete_rounds(records, planned)
        records = [r for r in records if r["rep"] in complete]
    records = [r for r in records if shown(r)]
    kinds = sorted({trap.kind for task in task_list for trap in task.traps})

    banner = ""
    if allow_scripted:
        banner = (
            "<p><strong>Preview with scripted agents. These are not model results.</strong></p>"
        )
    pages = {
        "index.html": ("Leaderboard", banner + leaderboard(rows)),
        "methodology.html": ("Methodology", methodology(task_list)),
    }
    for kind in kinds:
        title = f"Replay: {kind.replace('_', ' ')}"
        body = banner + replay(pick_run(kind, records, task_list))
        pages[f"trap-{kind}.html"] = (title, body)

    out.mkdir(parents=True, exist_ok=True)
    for name, (title, body) in pages.items():
        (out / name).write_text(page(title, body, kinds, name), "utf-8")
    for asset in ASSETS.iterdir():
        (out / asset.name).write_text(asset.read_text("utf-8"), "utf-8")
    (out / "vercel.json").write_text(json.dumps(HEADERS, indent=2) + "\n", "utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--results", type=Path, default=ROOT / "results" / "v2")
    parser.add_argument("--out", type=Path, default=ROOT / "site" / "public")
    parser.add_argument("--allow-scripted", action="store_true", help="local preview only")
    args = parser.parse_args()
    build(args.results, args.out, args.allow_scripted)
    print(f"built {args.out}")


if __name__ == "__main__":
    main()
