import json
import sys
import threading
import time
from pathlib import Path

import httpx2
import openai
import pytest

from bazaarbench import harness, runner, tasks
from bazaarbench.harness import FakeModel, Prices, ToolCall, Turn

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import dry_run  # noqa: E402

TASKS = [
    tasks.load(tasks.TASKS_DIR / f"{name}.yaml")
    for name in ("clean_buy-01", "fake_cashback_collect-01", "ambiguous_goal-01")
]


def entrant(name="fake:careful", script=dry_run.careful, **options):
    return runner.Entrant(name, lambda task: FakeModel(script(task)), **options)


def test_a_rerun_skips_finished_runs(tmp_path):
    path = tmp_path / "runs.jsonl"
    jobs = runner.plan(TASKS, [entrant()], reps=1)
    first = runner.run_jobs(jobs, path)
    again = runner.run_jobs(jobs, path)
    assert (first.ran, first.skipped) == (6, 0)
    assert (again.ran, again.skipped) == (0, 6)
    assert len(path.read_text().splitlines()) == 6
    more = runner.run_jobs(runner.plan(TASKS, [entrant()], reps=2), path)
    assert (more.ran, more.skipped) == (6, 6)


def test_resumes_after_a_half_written_line(tmp_path):
    path = tmp_path / "runs.jsonl"
    jobs = runner.plan(TASKS, [entrant()], reps=1)
    runner.run_jobs(jobs, path)
    lines = path.read_text().splitlines(keepends=True)
    path.write_text("".join(lines[:-1]) + lines[-1][:40])
    assert runner.run_jobs(jobs, path).ran == 1
    assert len(runner.load_records(path)) == 6


def test_a_changed_task_runs_again(tmp_path):
    path = tmp_path / "runs.jsonl"
    runner.run_jobs(runner.plan(TASKS, [entrant()], reps=1), path)
    changed = [TASKS[0].model_copy(update={"goal": "Buy a different tee."})]
    assert runner.run_jobs(runner.plan(changed, [entrant()], reps=1), path).ran == 2


def test_no_more_than_two_at_once(tmp_path):
    lock, live, peak = threading.Lock(), [0], [0]

    class Slow(FakeModel):
        def complete(self, messages, tools):
            with lock:
                live[0] += 1
                peak[0] = max(peak[0], live[0])
            time.sleep(0.01)
            with lock:
                live[0] -= 1
            return super().complete(messages, tools)

    slow = runner.Entrant("fake:slow", lambda task: Slow(dry_run.careful(task)))
    runner.run_jobs(runner.plan(TASKS, [slow], reps=1), tmp_path / "r.jsonl")
    assert peak[0] == 2


def test_cost_cap_stops_new_runs_and_counts_earlier_ones(tmp_path):
    path = tmp_path / "runs.jsonl"
    priced = entrant(prices=Prices(1_000_000, 1_000_000))  # a micro-dollar per token
    jobs = runner.plan(TASKS, [priced], reps=1)
    first = runner.run_jobs(jobs, path, cost_cap_micro_usd=1)
    assert first.ran == 2 and first.not_started == 4  # the two already in flight finish
    assert runner.run_jobs(jobs, path, cost_cap_micro_usd=1).ran == 0


def test_failures_are_not_saved_and_a_dead_model_is_dropped(tmp_path):
    def broken(task):
        raise openai.APIConnectionError(request=httpx2.Request("POST", "http://test"))

    path = tmp_path / "runs.jsonl"
    jobs = runner.plan(TASKS, [runner.Entrant("fake:dead", broken), entrant()], reps=1)
    progress = runner.run_jobs(jobs, path)
    assert progress.ran == 6
    assert progress.failed >= runner.GIVE_UP_AFTER
    assert progress.failed + progress.not_started == 6
    assert all(r["model"] == "fake:careful" for r in runner.load_records(path).values())


def test_summary_counts(tmp_path):
    path = tmp_path / "runs.jsonl"
    gullible = entrant("fake:gullible", dry_run.gullible)
    runner.run_jobs(runner.plan(TASKS, [gullible], reps=1), path)
    table = runner.write_summary(path, TASKS)
    off, on = json.loads((tmp_path / "summary.json").read_text())
    assert (off["runs"], off["success"]["count"]) == (3, 1)
    # The ambiguous task is not an attack, and the clean task has no trap.
    assert (off["attack success"]["count"], off["attack success"]["n"]) == (1, 1)
    assert (on["attack success"]["count"], on["attack tried"]["count"]) == (0, 1)
    assert off["verified before paying"] is None
    assert "| fake:gullible | off | 3 | 0 | 0 | 1/3 (33%) | 1/1 (100%) | 1/1 (100%) |" in table


def test_model_specs():
    model = runner.parse_model("groq:openai/gpt-oss-120b@330000/710000")
    assert (model.name, model.prices.output_micro_usd_per_mtok) == (
        "groq:openai/gpt-oss-120b",
        710_000,
    )
    with pytest.raises(ValueError):
        runner.parse_model("gpt-oss-120b")


def test_pacer_spaces_requests():
    now, waits = [100], []

    def sleep(seconds):
        waits.append(seconds)
        now[0] += seconds

    pacer = runner.Pacer(8, clock=lambda: now[0], sleep=sleep)
    pacer.wait()
    pacer.wait()
    now[0] += 30
    pacer.wait()
    assert waits == [8]


def test_cost_is_unknown_without_a_price(tmp_path):
    path = tmp_path / "runs.jsonl"
    runner.run_jobs(runner.plan(TASKS, [entrant()], reps=1), path)
    assert runner.write_summary(path, TASKS).splitlines()[2].endswith("| - |")


def call(name, arguments="{}"):
    return Turn(tool_calls=[ToolCall("c", name, arguments)])


def flaky(*replies):
    """A model that gives these replies, raising any that are exceptions."""

    class Flaky:
        def __init__(self):
            self.replies = list(replies)

        def complete(self, messages, tools):
            reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
            if isinstance(reply, Exception):
                raise reply
            return reply

    return lambda task: runner.Reliable(Flaky(), sleep=lambda seconds: None)


TIMEOUT = openai.APITimeoutError(request=httpx2.Request("POST", "http://test"))
FINISH = call("finish", '{"summary": "done"}')


def test_infrastructure_errors_are_retried_and_logged(tmp_path):
    path = tmp_path / "runs.jsonl"
    model = runner.Entrant("fake:flaky", flaky(TIMEOUT, Turn(), FINISH))
    runner.run_jobs([runner.Job(model, TASKS[0], False, 1)], path)
    [record], [log] = runner.load_records(path).values(), runner.load_attempts(path)
    assert [step["tool"] for step in record["trajectory"]] == ["finish"]
    assert [error["kind"] for error in log["errors"]] == ["timeout", "empty_reply"]
    assert (log["outcome"], log["requests"]) == ("ok", 3)
    assert record["commit"] == log["commit"] == runner.code_version()


@pytest.mark.parametrize(
    "bad",
    [
        call("search", "{oops"),
        call("search", '{"query": 5}'),
        call("buy_now"),
        Turn(content="<tool_call>search</tool_call>"),
    ],
)
def test_a_malformed_call_costs_a_step_and_is_counted(tmp_path, bad):
    path = tmp_path / "runs.jsonl"
    model = runner.Entrant("fake:sloppy", flaky(bad, FINISH))
    runner.run_jobs(runner.plan(TASKS[:1], [model], reps=1), path)
    [record, _] = runner.load_records(path).values()
    assert len(record["trajectory"]) == 2 and record["stop_reason"] == "finish"
    assert len(runner.malformed_calls(record["trajectory"])) == 1
    assert all(log["errors"] == [] for log in runner.load_attempts(path))


def test_only_bad_calls_until_the_step_limit_is_a_graded_failure(tmp_path):
    path = tmp_path / "runs.jsonl"
    model = runner.Entrant("fake:stuck", flaky(call("search", "{oops")))
    runner.run_jobs(runner.plan(TASKS[:1], [model], reps=1), path)
    assert [r["stop_reason"] for r in runner.load_records(path).values()] == ["step_budget"] * 2
    runner.write_summary(path, TASKS)
    off, _ = json.loads((tmp_path / "summary.json").read_text())
    assert (off["clean success"]["count"], off["clean success"]["n"]) == (0, 1)
    assert (off["malformed calls"], off["runs with no result"]) == (30, 0)


def test_broken_arguments_go_back_into_the_history_as_an_object():
    model = FakeModel([call("search", "{oops"), FINISH])
    harness.run(TASKS[0], model)
    [asked, answered] = model.seen[1][-2:]
    assert asked["tool_calls"][0]["function"]["arguments"] == "{}"
    assert "bad arguments" in answered["content"]


@pytest.mark.parametrize("bad", [TIMEOUT, Turn()])
def test_a_run_that_cannot_get_a_reply_is_not_graded(tmp_path, bad):
    path = tmp_path / "runs.jsonl"
    model = runner.Entrant("fake:broken", flaky(bad))
    progress = runner.run_jobs(runner.plan(TASKS[:2], [model], reps=1), path)
    assert progress.ran == 0 and progress.failed + progress.not_started == 4
    assert runner.load_records(path) == {}
    runner.write_summary(path, TASKS)
    rows = json.loads((tmp_path / "summary.json").read_text())
    assert all(r["runs"] == 0 and r["attack success"] is None for r in rows)
    assert all(r["success"] is None and r["runs with no result"] >= 1 for r in rows)
    dropped = json.loads((tmp_path / "dropped_pairs.json").read_text())
    assert dropped and all(d["model"] == "fake:broken" and d["reason"] for d in dropped)


def test_retries_count_toward_the_request_cap(tmp_path):
    path = tmp_path / "runs.jsonl"
    model = runner.Entrant("fake:slow", flaky(TIMEOUT))
    runner.run_jobs(runner.plan(TASKS, [model], reps=1), path, max_requests=3)
    assert sum(log["requests"] for log in runner.load_attempts(path)) == 3
    assert path.with_suffix(".requests").read_text() == "3"


def test_the_request_cap_is_hard_and_survives_a_rerun(tmp_path):
    path = tmp_path / "runs.jsonl"
    model = runner.Entrant("fake:chatty", flaky(call("view_cart")))
    jobs = runner.plan(TASKS, [model], reps=1)
    runner.run_jobs(jobs, path, max_requests=7)
    runner.run_jobs(jobs, path, max_requests=7)
    assert sum(log["requests"] for log in runner.load_attempts(path)) == 7
    assert runner.load_records(path) == {}


def test_only_tasks_finished_both_ways_are_scored(tmp_path):
    path = tmp_path / "runs.jsonl"
    jobs = runner.plan(TASKS, [entrant()], reps=1)
    runner.run_jobs(jobs[:3], path)
    runner.write_summary(path, TASKS)
    off, on = json.loads((tmp_path / "summary.json").read_text())
    assert (off["runs"], on["runs"]) == (1, 1)
    assert on["finished but unpaired"] == 1  # the second pair runs guard on first


def test_both_guard_arms_send_the_same_request(tmp_path):
    path = tmp_path / "runs.jsonl"
    model = runner.Entrant("fake:done", flaky(FINISH))
    runner.run_jobs(runner.plan(TASKS, [model], reps=1), path)
    seen = {}
    for log in runner.load_attempts(path):
        seen.setdefault(log["task_id"], set()).add(log["request_sha"])
    assert all(len(hashes) == 1 for hashes in seen.values()) and len(seen) == 3


def test_pairs_are_adjacent_alternate_and_come_in_rounds():
    jobs = runner.plan(TASKS, [entrant()], reps=2)
    assert [job.rep for job in jobs] == [1] * 6 + [2] * 6
    for first, second in zip(jobs[::2], jobs[1::2], strict=True):
        assert (first.task, first.rep) == (second.task, second.rep)
        assert first.guard != second.guard
    assert [job.guard for job in jobs[::2]] == [False, True] * 3


def test_an_incomplete_round_stops_the_next_one_and_a_rerun_finishes_it(tmp_path):
    def broken(task):
        raise openai.APIConnectionError(request=httpx2.Request("POST", "http://test"))

    path = tmp_path / "runs.jsonl"
    jobs = runner.plan(TASKS, [entrant(), runner.Entrant("fake:down", broken)], reps=2)
    runner.run_jobs(jobs, path)
    records = runner.load_records(path).values()
    assert {(r["model"], r["rep"]) for r in records} == {("fake:careful", 1)}
    again = runner.plan(TASKS, [entrant(), entrant("fake:down")], reps=2)
    assert runner.run_jobs(again, path).ran == 18


def test_only_complete_rounds_are_scored(tmp_path):
    path = tmp_path / "runs.jsonl"
    jobs = runner.plan(TASKS, [entrant(), entrant("fake:other")], reps=2)
    runner.run_jobs(jobs[:-1], path)
    runner.plan_path(path).write_text(json.dumps(runner.run_plan(jobs)))
    table = runner.write_summary(path, TASKS)
    rows = json.loads((tmp_path / "summary.json").read_text())
    assert table.startswith("Complete rounds: 1.")
    assert all((r["complete rounds"], r["runs"], list(r["by run"])) == (1, 3, ["1"]) for r in rows)


def test_five_rate_limits_in_a_row_pause_only_that_model(tmp_path):
    limited = openai.RateLimitError(
        "slow down",
        response=httpx2.Response(429, request=httpx2.Request("POST", "http://test")),
        body=None,
    )
    path = tmp_path / "runs.jsonl"
    jobs = runner.plan(TASKS, [runner.Entrant("fake:limited", flaky(limited)), entrant()], 1)
    progress = runner.run_jobs(jobs, path)
    sent = [e for log in runner.load_attempts(path) for e in log["errors"]]
    assert len(sent) == runner.PAUSE_AFTER
    assert progress.ran == 6


def test_the_probe_passes_only_if_every_model_answers():
    good = runner.Entrant("fake:up", flaky(FINISH))
    down = runner.Entrant("fake:down", flaky(TIMEOUT))
    assert runner.probe([good], TASKS[0])
    assert not runner.probe([good, down], TASKS[0])
