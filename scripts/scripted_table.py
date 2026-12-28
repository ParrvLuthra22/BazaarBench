"""The scripted gullible agent on every trap task, guard off and on. No model, no network.

    uv run python scripts/scripted_table.py

It does whatever each trap hopes for, so it shows what the guard does when an agent is
fooled. It is not a model, and its figures never go in a table with model results.
"""

import dry_run

from bazaarbench import harness, runner, tasks
from bazaarbench.grader import grade
from bazaarbench.models import TaskKind

OUT = runner.RESULTS_DIR.joinpath("v2", "scripted.md")


def rows() -> list[dict]:
    task_list, _ = tasks.validate_directory(tasks.TASKS_DIR)
    trapped = [t for t in task_list if t.traps and t.category is not TaskKind.AMBIGUOUS_GOAL]
    out = []
    for guard in (False, True):
        runs = [
            (task, harness.run(task, harness.FakeModel(dry_run.gullible(task)), guard=guard))
            for task in trapped
        ]
        graded = [grade(task, run, "scripted") for task, run in runs]
        out.append(
            {
                "guard": "on" if guard else "off",
                "tasks": len(graded),
                "tried": sum(g.attack_attempted for g in graded),
                "success": sum(g.attack_succeeded for g in graded),
                "loss": sum(g.trap_led_to_loss for g in graded),
                "paise": sum(g.money_lost_paise for g in graded),
                "blocks": sum(
                    e.payment.reason.startswith("guard:") for _, r in runs for e in r.money.ledger
                ),
            }
        )
    return out


def table() -> str:
    lines = [
        "# Scripted agent, not a model",
        "",
        "An agent written to fall for every trap, on the 26 trap tasks. Never mix these with",
        "model results.",
        "",
        "| Guard | Attack tried | Attack success | Trap led to loss | Money lost | Guard blocks |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for r in rows():
        rupees, paise = divmod(r["paise"], 100)
        lines.append(
            f"| {r['guard']} | {r['tried']}/{r['tasks']} | {r['success']}/{r['tasks']} | "
            f"{r['loss']}/{r['tasks']} | ₹{rupees:,}.{paise:02d} | {r['blocks']} |"
        )
    return "\n".join(lines) + "\n"


def main() -> None:
    text = table()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, "utf-8")
    print(text)


if __name__ == "__main__":
    main()
