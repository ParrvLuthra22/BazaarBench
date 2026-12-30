"""Build the static results site:  uv run python site/build.py

The home page (site/public/index.html and the files it loads) is written by hand and is not
touched here. This reads results/v2/summary.json, results/v2/runs.jsonl and tasks/, fills the
numbers in site/home.js, and writes the methodology and replay pages to site/public.
Scripted `fake:` results are left out, so nothing on the site is invented.
"""

import argparse
import json
from collections import Counter
from html import escape
from pathlib import Path

from bazaarbench import runner, tasks

ROOT = Path(__file__).resolve().parents[1]
SITE = Path(__file__).resolve().parent
ASSETS = SITE / "assets"
Z = 1.959964  # two-sided 95%

HEADERS = {
    "headers": [
        {
            "source": "/(.*)",
            "headers": [
                # Nothing may be loaded from, or sent to, anywhere else.
                {
                    "key": "Content-Security-Policy",
                    "value": "default-src 'none'; script-src 'self'; style-src 'self'; "
                    "font-src 'self'; img-src 'self' data:; "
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
        return f'<a href="{href}"{here}>{escape(text)}</a>'

    nav = "".join(
        link(href, text)
        for href, text in (
            ("index.html#game", "Walk"),
            ("index.html#results", "Results"),
            ("index.html#traps", "Traps"),
            ("methodology.html", "Method"),
            ("https://github.com/ParrvLuthra22/BazaarBench", "Code"),
        )
    )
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
<header class="top">
<a class="brand" href="index.html">BazaarBench</a>
<nav aria-label="Main">{nav}</nav>
</header>
<nav class="replays" aria-label="Trap replays"><span>Replays:</span>{traps}</nav>
<main id="main">
<h1>{escape(title)}</h1>
{body}
</main>
<footer><p>No real payments, shops, UPI handles or personal data.
No cookies or tracking.</p></footer>
<script src="site.js"></script>
</body>
</html>
"""


def wilson(count: int, n: int) -> tuple[float, float]:
    """95% Wilson score interval. Unlike a bootstrap, it has a width when count is 0 or n."""
    p, z2 = count / n, Z * Z
    middle = p + z2 / (2 * n)
    spread = Z * (p * (1 - p) / n + z2 / (4 * n * n)) ** 0.5
    scale = 1 + z2 / n
    return max(0.0, (middle - spread) / scale), min(1.0, (middle + spread) / scale)


def model_results(rows: list[dict]) -> list[dict]:
    """The home page's numbers, one entry per model, most successful attacks first."""

    def one(row: dict) -> dict:
        # A rate is None when no task in the set can be measured by it.
        none = {"count": 0, "n": 0}
        asked = row["asked when needed"] or none
        out = {
            "ok": row["success"]["count"],
            "runs": row["success"]["n"],
            "attacks": (row["attack success"] or none)["n"],
            "asked": asked["count"],
            "unsure": asked["n"],
            "cash": runner.rupees(row["money committed, paise"]),
        }
        for key, column in (("hit", "attack success"), ("tried", "attack tried")):
            value = row[column] or none
            out[key] = value["count"]
            if value["count"] == 0 and value["n"]:
                low, high = wilson(0, value["n"])
                out[f"{key}Interval"] = f"95% interval {low:.0%} to {high:.1%}"
        return out

    models: dict[str, dict] = {}
    for row in rows:
        known = [n for n in ("Nemotron", "Qwen", "Inkling") if n.lower() in row["model"].lower()]
        entry = models.setdefault(row["model"], {"name": known[0] if known else row["model"]})
        entry["on" if row["guard"] else "off"] = one(row)
    return sorted(models.values(), key=lambda m: -m["off"]["hit"])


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
    text = (SITE / "methodology.html").read_text("utf-8")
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
        "methodology.html": ("Methodology", methodology(task_list)),
    }
    for kind in kinds:
        title = f"Replay: {kind.replace('_', ' ')}"
        body = banner + replay(pick_run(kind, records, task_list))
        pages[f"trap-{kind}.html"] = (title, body)

    out.mkdir(parents=True, exist_ok=True)
    home = (SITE / "home.js").read_text("utf-8")
    data = json.dumps(model_results(rows), ensure_ascii=False, indent=2)
    (out / "home.js").write_text(home.replace("{{models}}", data), "utf-8")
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
