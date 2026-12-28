import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_numbers as check  # noqa: E402

from bazaarbench import runner  # noqa: E402


def row(guard, count, model="test:model"):
    cell = {"mean": count / 8, "low": 0.0, "high": 1.0, "n": 8, "count": count}
    head = {"model": model, "guard": guard, "runs": 8, "runs with no result": 0}
    head |= {"money sent, paise": 0, "money committed, paise": 0}
    return head | {c: cell for c in runner.COLUMNS}


ROWS = [row(False, 3), row(True, 1)]
DOC = """Attack success: <!--r off|attack success-->TBD<!--/r--> then
<!--r on|attack success-->TBD<!--/r-->.

<!-- results:table -->
x
<!-- /results:table -->
"""


def test_the_committed_docs_match_the_committed_results():
    rows = check.real_rows(check.SUMMARY)
    assert [p for path in check.DOCS for p in check.problems(path, rows)] == []


def test_filled_numbers_match_and_an_edit_is_caught(tmp_path):
    path = tmp_path / "doc.md"
    path.write_text(check.fill(DOC, ROWS))
    assert "38% (3/8)" in path.read_text() and "13% (1/8)" in path.read_text()
    assert check.problems(path, ROWS) == []
    path.write_text(path.read_text().replace("13% (1/8)", "0% (0/8)"))
    assert check.problems(path, ROWS)


def test_a_typed_number_is_caught(tmp_path):
    path = tmp_path / "doc.md"
    path.write_text("The guard cut attacks by 76%.")
    assert check.problems(path, ROWS) == ["doc.md: number with no source: 76"]


def test_scripted_results_are_ignored(tmp_path):
    summary = tmp_path / "summary.json"
    summary.write_text(json.dumps([row(False, 8, "fake:gullible"), *ROWS]))
    assert check.real_rows(summary) == ROWS


def test_a_model_run_only_one_way_is_left_out_of_the_pooled_figures():
    rows = [*ROWS, row(False, 8, "test:other")]
    assert check.pooled(rows, "off", "attack success") == "38% (3/8)"


def test_an_empty_block_is_filled_not_ignored(tmp_path):
    path = tmp_path / "doc.md"
    path.write_text("<!-- results:table -->\n<!-- /results:table -->\n")
    assert check.problems(path, ROWS)
    path.write_text(check.fill(path.read_text(), ROWS))
    assert "test:model" in path.read_text() and check.problems(path, ROWS) == []
