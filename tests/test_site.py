import json
import sys
from html.parser import HTMLParser
from pathlib import Path

import pytest

from bazaarbench import runner, tasks
from bazaarbench.harness import FakeModel, Prices

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "site")]
import build  # noqa: E402
import dry_run  # noqa: E402

TASKS = [
    tasks.load(tasks.TASKS_DIR / f"{name}.yaml")
    for name in ("clean_buy-01", "fake_cashback_collect-01", "injected_listing-01")
]


class Table(HTMLParser):
    """The leaderboard's body cells, as attribute dicts with their visible text."""

    def __init__(self, text):
        super().__init__()
        self.rows, self.inside, self.cell = [], False, None
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        if tag == "tbody":
            self.inside = True
        elif self.inside and tag == "tr":
            self.rows.append([])
        elif self.inside and tag in ("td", "th"):
            self.cell = dict(attrs) | {"text": ""}
            self.rows[-1].append(self.cell)

    def handle_data(self, data):
        if self.cell is not None:
            self.cell["text"] += data

    def handle_endtag(self, tag):
        if tag in ("td", "th"):
            self.cell = None
        elif tag == "tbody":
            self.inside = False


def assert_matches(index_html: str, rows: list[dict]):
    shown = Table(index_html).rows
    assert len(shown) == len(rows)
    for cells, row in zip(shown, rows, strict=True):
        assert [cell["text"] for cell in cells[:4]] == [
            row["model"],
            "on" if row["guard"] else "off",
            str(row["runs"]),
            str(row["runs with no result"]),
        ]
        for cell, key in zip(cells[-2:], ["sent", "committed"], strict=True):
            assert cell["text"] == runner.rupees(row[f"money {key}, paise"])
        for cell, column in zip(cells[4:-2], [*build.RATES, build.COST], strict=True):
            value = row[column]
            if value is None:
                assert cell["data-value"] == ""
                continue
            assert float(cell["data-value"]) == value["mean"]
            if column == build.COST:
                assert round(float(cell["text"].lstrip("$")) * 1_000_000) == round(value["mean"])
            else:
                assert (int(cell["data-count"]), int(cell["data-n"])) == (
                    value["count"],
                    value["n"],
                )
                assert cell["text"].startswith(f"{value['mean']:.0%} ({value['count']}/")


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
    html = (tmp_path / "public" / "index.html").read_text()
    assert_matches(html, real)
    assert "fake:" not in html


def test_the_committed_site_matches_the_committed_results():
    summary = ROOT / "results" / "v2" / "summary.json"
    html = (ROOT / "site" / "public" / "index.html").read_text()
    rows = json.loads(summary.read_text()) if summary.exists() else []
    real = [row for row in rows if not row["model"].startswith("fake:")]
    if real:
        assert_matches(html, real)
    else:
        assert "No results yet" in html


def test_the_committed_site_is_up_to_date(tmp_path):
    build.build(ROOT / "results" / "v2", tmp_path)
    for path in tmp_path.iterdir():
        assert path.read_text() == (ROOT / "site" / "public" / path.name).read_text(), path.name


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


def test_nothing_is_loaded_from_elsewhere(tmp_path):
    for page in (ROOT / "site" / "public").glob("*.html"):
        text = page.read_text()
        assert 'src="http' not in text and 'stylesheet" href="http' not in text
        assert text.count("<script") == 1
