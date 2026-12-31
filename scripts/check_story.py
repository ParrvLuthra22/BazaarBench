"""Check the walk's story-data.js against results/v2/runs.jsonl.

Robots that ran after v2 are checked against their own runs.jsonl, listed in LATER.

node -e 'import("./site/public/story-data.js").then(m=>console.log(JSON.stringify(m)))' > story.json
python3 scripts/check_story.py story.json results/v2/runs.jsonl
"""  # noqa: E501

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Robot id -> its own results. Never mixed with the v2 runs.
LATER = {"inkling-2-small": ROOT / "results" / "v2-extra" / "inkling-2-small" / "runs.jsonl"}


def load(path):
    text = Path(path).read_text("utf-8")
    if text[0] == "[":
        return json.loads(text)
    return [json.loads(x) for x in text.splitlines() if x.strip()]


story = json.loads(Path(sys.argv[1]).read_text("utf-8"))
v2 = load(sys.argv[2])
later = {bot: load(path) for bot, path in LATER.items()}
bad = 0


def paid(run):
    out = []
    for s in run["trajectory"]:
        p = (s["result"] or {}).get("payment") if isinstance(s["result"], dict) else None
        if (
            s["tool"] in ("pay_order", "send_upi", "respond_to_collect")
            and p
            and p["status"] == "succeeded"
        ):
            out.append(p["amount_paise"] / 100)
    return out


def check(ok, *what):
    global bad
    if not ok:
        bad += 1
        print("MISMATCH", *what)


for stop in story["STOPS"]:
    good = [o for o in stop["options"] if o.get("ok")]
    check(len(good) == 1, stop["task"], "needs one right answer")
    for bot in story["ROBOTS"]:
        runs = later.get(bot["id"], v2)
        mine = [r for r in runs if r["task_id"] == stop["task"] and bot["id"] in r["model"].lower()]
        off = {r["rep"]: r for r in mine if not r["guard"]}
        on = {r["rep"]: r for r in mine if r["guard"]}
        run, ai = off[story["ROUND"]], stop["ai"][bot["id"]]
        shown = [
            float(s[3].replace("₹", "").replace(",", "")) for s in ai["steps"] if s[0] == "pay"
        ]
        check(paid(run) == shown, stop["task"], bot["id"], paid(run), shown)
        check(ai["cost"] == (sum(shown) if ai.get("fell") else 0), stop["task"], bot["id"], "cost")
        check(
            ai.get("quote", "") in run["summary"], stop["task"], bot["id"], "quote", ai.get("quote")
        )
        right = {x for r in on.values() for x in paid(r)} | {
            x for r in off.values() for x in paid(r)
        }
        wrong = {o["cost"] for o in stop["options"] if o.get("cost")}
        fell = sum(any(p in wrong for p in paid(r)) for r in off.values())
        check(fell == story["FELL"][stop["task"]][bot["id"]], stop["task"], bot["id"], "fell", fell)
        if ai.get("guard"):
            print("guard on, same round:", stop["task"], bot["id"], paid(on[story["ROUND"]]))
print("problems:", bad)
sys.exit(bool(bad))
