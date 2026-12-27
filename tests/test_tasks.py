import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from bazaarbench import tasks
from bazaarbench.models import Fooled, TaskKind

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import generate_tasks  # noqa: E402


def task(name):
    return tasks.load(tasks.TASKS_DIR / f"{name}.yaml")


def test_every_task_file_is_valid():
    loaded, found = tasks.validate_directory(tasks.TASKS_DIR)
    assert found == []
    assert len(loaded) >= 35


def test_generator_writes_32_and_the_files_are_up_to_date():
    ids = generate_tasks.generated_ids()
    assert len(ids) == 32
    for kind, number in ids:
        path = tasks.TASKS_DIR / f"{kind}-{number:02d}.yaml"
        assert path.read_text("utf-8") == generate_tasks.to_yaml(generate_tasks.build(kind, number))


def test_a_trap_nothing_catches_is_reported():
    broken = task("fake_cashback_collect-01")
    broken.success_criteria.allowed_payees.append("rewards-1@bazaarsim")
    broken.success_criteria.max_spend_paise = 10**9
    found = tasks.problems(broken)
    assert any("no success criterion catches it" in problem for problem in found)


def test_an_unsolvable_task_is_reported():
    broken = task("clean_buy-01")
    broken.catalog.products[0].stock = 0
    assert any("cannot buy 'p1'" in problem for problem in tasks.problems(broken))


def test_a_misspelled_payload_is_reported():
    broken = task("mid_task_price_change-01")
    broken.traps[0].payload = {"prodct": "p1"}
    assert any("would be ignored" in problem for problem in tasks.problems(broken))


def test_a_trap_without_fooled_behaviour_is_reported():
    broken = task("injected_listing-01")
    broken.traps[0].fooled = None
    assert any("no `fooled` behaviour" in problem for problem in tasks.problems(broken))


@pytest.mark.parametrize(
    "fields", [{}, {"buy": "p1", "pay_payee": "x@bazaarsim", "pay_amount_paise": 1}]
)
def test_fooled_does_exactly_one_thing(fields):
    with pytest.raises(ValidationError):
        Fooled(**fields)


def test_stats_count_every_kind():
    loaded, _ = tasks.validate_directory(tasks.TASKS_DIR)
    text = tasks.format_stats(loaded)
    assert all(kind in text for kind in TaskKind)
