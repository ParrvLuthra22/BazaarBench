import sys
from pathlib import Path

import httpx
import pytest

from bazaarbench import runner, tasks, tracing
from bazaarbench.harness import FakeModel, Prices

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import dry_run  # noqa: E402
import error_analysis  # noqa: E402

TASK = tasks.load(tasks.TASKS_DIR / "fake_cashback_collect-01.yaml")


def records(tmp_path, name="fake:gullible", script=dry_run.gullible):
    entrant = runner.Entrant(name, lambda task: FakeModel(script(task)), Prices(10**6, 10**6))
    path = tmp_path / "runs.jsonl"
    runner.run_jobs(runner.plan([TASK], [entrant], reps=1), path)
    return list(runner.load_records(path).values())


def test_one_trace_per_run_and_one_span_per_step(tmp_path):
    first, second = records(tmp_path)
    root, *steps = tracing.spans(first)
    assert root.parent_span_id is None
    assert len(steps) == len(first["trajectory"])
    assert {s.trace_id for s in steps} == {root.trace_id}
    assert {s.parent_span_id for s in steps} == {root.span_id}
    assert steps[0].name == "view_cart"
    assert steps[0].attributes["arguments"] == "{}" and "result" in steps[0].attributes
    assert steps[0].cost_usd == first["trajectory"][0]["cost_micro_usd"] / 1_000_000
    assert steps[0].end_time >= steps[0].start_time
    assert tracing.spans(second)[0].trace_id != root.trace_id
    assert tracing.spans(first)[0].span_id == root.span_id  # resending adds nothing


def test_runner_hands_each_new_run_to_tracing(tmp_path):
    sent = []
    entrant = runner.Entrant("fake:c", lambda task: FakeModel(dry_run.careful(task)))
    jobs = runner.plan([TASK], [entrant], reps=1)
    for _ in range(2):
        runner.run_jobs(jobs, tmp_path / "r.jsonl", on_record=sent.append)
    assert len(sent) == 2


def test_tracing_is_off_without_both_settings(monkeypatch):
    monkeypatch.setenv("VANTAGE_API_KEY", "k")
    monkeypatch.delenv("VANTAGE_BASE_URL", raising=False)
    assert tracing.client_from_env() is None


def test_verify_reports_runs_that_did_not_arrive(tmp_path):
    first, second = records(tmp_path)
    there = str(tracing.trace_id(first))

    def answer(request):
        if request.url.path.endswith(there):
            return httpx.Response(200, json={"spans": [{}] * (len(first["trajectory"]) + 1)})
        return httpx.Response(404)

    http = httpx.Client(base_url="http://test", transport=httpx.MockTransport(answer))
    [problem] = tracing.missing([first, second], http)
    assert "HTTP 404" in problem


def test_scripted_runs_are_never_sampled(tmp_path):
    assert error_analysis.sample(records(tmp_path), [TASK], n=40) == []


def test_report_needs_every_note_and_counts_categories(tmp_path):
    items = error_analysis.sample(records(tmp_path, "test:model"), [TASK], n=40)
    assert len(items) == 2 and items[0]["note"] == items[0]["category"] == ""
    with pytest.raises(ValueError, match="unfinished"):
        error_analysis.report(items)
    for item in items:
        item["note"], item["category"] = "a note", "a category"
    text = error_analysis.report(items)
    assert "| a category | 2 |" in text
    assert text.count("**test:model") == 2
