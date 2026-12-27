import json
import sys
import threading
import time
from pathlib import Path

import httpx2
import openai
import pytest

from bazaarbench import runner, tasks
from bazaarbench.harness import FakeModel, Prices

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
    assert "| fake:gullible | off | 3 | 1/3 (33%) | 1/1 (100%) |" in table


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
