"""The committed v1 results agree with the committed raw runs."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import add_money_lost  # noqa: E402

RUNS = Path(__file__).resolve().parents[1] / "results" / "runs.jsonl"


def test_money_lost_in_the_summary_matches_the_raw_runs():
    rows = json.loads(RUNS.with_name("summary.json").read_text("utf-8"))
    assert rows == add_money_lost.updated(RUNS)
    for row in rows:
        lost = row["money lost"]
        parts = lost["paid with no matching order"], lost["other wrong purchases"]
        assert lost["total paise"] == sum(part["paise"] for part in parts)
