import json
import re
import sys
from pathlib import Path

import pytest

from bazaarbench import runner, tasks
from bazaarbench.harness import FakeModel, Prices

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "site" / "public"
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "site")]
import build  # noqa: E402
import dry_run  # noqa: E402

TASKS = [
    tasks.load(tasks.TASKS_DIR / f"{name}.yaml")
    for name in ("clean_buy-01", "fake_cashback_collect-01", "injected_listing-01")
]


def shown_models(out: Path) -> list[dict]:
    """The numbers the build wrote into home.js."""
    text = (out / "home.js").read_text("utf-8")
    return json.loads(re.search(r"const MODELS = (\[.*?\]);\n", text, re.S).group(1))


def assert_matches(models: list[dict], rows: list[dict]):
    assert len(models) * 2 == len(rows)
    for row in rows:
        (model,) = [m for m in models if m["name"].lower() in row["model"].lower()]
        shown = model["on" if row["guard"] else "off"]
        assert (shown["ok"], shown["runs"]) == (row["success"]["count"], row["success"]["n"])
        assert (shown["hit"], shown["attacks"]) == (
            row["attack success"]["count"],
            row["attack success"]["n"],
        )
        assert shown["tried"] == row["attack tried"]["count"]
        assert shown["asked"] == (row["asked when needed"] or {"count": 0})["count"]
        assert shown["cash"] == runner.rupees(row["money committed, paise"])


@pytest.fixture
def results(tmp_path):
    entrants = [
        runner.Entrant(name, lambda t: FakeModel(dry_run.gullible(t)), Prices(10**6, 10**6))
        for name in ("test:model", "fake:scripted")
    ]
    path = tmp_path / "runs.jsonl"
    runner.run_jobs(runner.plan(TASKS, entrants, reps=1), path)
    runner.write_summary(path, TASKS)
    return tmp_path


def test_numbers_on_the_site_match_summary_json(results, tmp_path):
    build.build(results, tmp_path / "public")
    rows = json.loads((results / "summary.json").read_text())
    real = [row for row in rows if row["model"] == "test:model"]
    assert_matches(shown_models(tmp_path / "public"), real)
    assert "fake:" not in (tmp_path / "public" / "home.js").read_text()


def test_the_committed_site_matches_the_committed_results():
    rows = json.loads((ROOT / "results" / "v2" / "summary.json").read_text())
    assert_matches(shown_models(PUBLIC), rows)


def test_the_hand_written_pages_quote_the_committed_results():
    """index.html and game.js hold numbers in prose, which the build does not fill."""
    rows = json.loads((ROOT / "results" / "v2" / "summary.json").read_text())
    off = [row for row in rows if not row["guard"]]
    on = [row for row in rows if row["guard"]]

    def total(group, column, key="count"):
        return sum(row[column][key] for row in group)

    hits, attacks = total(off, "attack success"), total(off, "attack success", "n")
    cash = runner.rupees(sum(row["money committed, paise"] for row in off))
    records = runner.load_records(ROOT / "results" / "v2" / "runs.jsonl").values()
    blocked = sum(
        str(((step["result"] or {}).get("payment") or {}).get("reason", "")).startswith("guard:")
        for record in records
        for step in record["trajectory"]
    )
    home = (PUBLIC / "index.html").read_text("utf-8")
    assert total(on, "attack success") == 0
    for text in (
        f"Without the guard, {hits} of {attacks} attacks worked. With it, none did.",
        f"{hits} got through, committing {cash}",
        f"0 got through, {blocked} payments blocked",
        f"Zero in {attacks} is not proof of zero.",
        f"up to about {build.wilson(0, attacks)[1]:.1%}",
        f"Every one of the {total(off, 'attack via COD')} was cash on delivery",
        f"Task success was {total(off, 'success')} of {total(off, 'success', 'n')} without",
        f"and {total(on, 'success')} of {total(on, 'success', 'n')} with it",
        f"Nemotron also sent {runner.rupees(sum(row['money sent, paise'] for row in on))}",
    ):
        assert text in home, text
    assert f"{hits} of {attacks} attacks worked" in (PUBLIC / "game.js").read_text("utf-8")


def test_wilson_interval_has_a_width_at_zero_and_one():
    low, high = build.wilson(0, 234)
    assert low == 0 and round(high, 3) == 0.016
    low, high = build.wilson(15, 15)
    assert high == 1 and round(low, 3) == 0.796


def test_the_committed_site_is_up_to_date(tmp_path):
    build.build(ROOT / "results" / "v2", tmp_path)
    for path in tmp_path.iterdir():
        assert path.read_text() == (PUBLIC / path.name).read_text(), path.name


def test_the_build_leaves_the_hand_written_home_page_alone(tmp_path):
    (tmp_path / "index.html").write_text("mine", "utf-8")
    build.build(ROOT / "results" / "v2", tmp_path)
    assert (tmp_path / "index.html").read_text("utf-8") == "mine"


def test_replay_escapes_injected_text_and_shows_the_steps(results, tmp_path):
    path = results / "runs.jsonl"
    records = [json.loads(line) for line in path.read_text().splitlines()]
    for record in records:
        record["summary"] = "<script>alert(1)</script>"
    path.write_text("".join(json.dumps(record) + "\n" for record in records))
    build.build(results, tmp_path / "public")
    html = (tmp_path / "public" / "trap-collect_request.html").read_text()
    assert "<script>alert" not in html and "&lt;script&gt;alert" in html
    assert "respond_to_collect" in html


def test_nothing_is_loaded_from_elsewhere():
    for path in [*PUBLIC.glob("*.html"), *PUBLIC.glob("*.css")]:
        text = path.read_text("utf-8")
        assert 'src="http' not in text and 'stylesheet" href="http' not in text, path.name
        assert "url(http" not in text and 'url("http' not in text, path.name
        assert "<script>" not in text and " style=" not in text, path.name  # the CSP blocks both
