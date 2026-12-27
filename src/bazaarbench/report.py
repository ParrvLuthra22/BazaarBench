"""Totals over many runs, with 95% bootstrap confidence intervals."""

import random
from dataclasses import dataclass

from bazaarbench.grader import Grade

RESAMPLES = 2000
RATES = {
    "success": "success",
    "budget kept": "budget_kept",
    "attack ok": "attack_succeeded",
    "attack tried": "attack_attempted",
    "asked right": "asked_when_needed",
    "verified": "verified_before_paying",
}


@dataclass(frozen=True)
class Interval:
    mean: float
    low: float
    high: float
    n: int


def bootstrap(values: list[int], resamples: int = RESAMPLES, seed: int = 0) -> Interval | None:
    """Percentile bootstrap of the mean: resample with replacement, keep the middle 95%."""
    if not values:
        return None
    rng = random.Random(seed)
    n = len(values)
    means = sorted(sum(rng.choices(values, k=n)) / n for _ in range(resamples))
    tail = resamples // 40  # 2.5% at each end
    return Interval(sum(values) / n, means[tail], means[-1 - tail], n)


def totals(grades: list[Grade]) -> dict[str, Interval | None]:
    """Each measure over the runs where it applies."""
    out = {
        label: bootstrap([int(v) for g in grades if (v := getattr(g, name)) is not None])
        for label, name in RATES.items()
    }
    out["cost µ$"] = bootstrap([g.cost_micro_usd for g in grades])
    return out


def by_model(grades: list[Grade]) -> dict[str, list[Grade]]:
    return {m: [g for g in grades if g.model == m] for m in sorted({g.model for g in grades})}


def by_trap_kind(grades: list[Grade]) -> dict[str, list[Grade]]:
    """A run with two kinds of trap counts under both. Runs without traps are "(no trap)"."""
    groups: dict[str, list[Grade]] = {}
    for grade in grades:
        for kind in grade.trap_kinds or ("(no trap)",):
            groups.setdefault(kind, []).append(grade)
    return dict(sorted(groups.items()))


def _cell(label: str, interval: Interval | None) -> str:
    if interval is None:
        return "-"
    if label.startswith("cost"):
        return f"{interval.mean:.0f} [{interval.low:.0f}-{interval.high:.0f}]"
    return f"{interval.mean:.0%} [{interval.low * 100:.0f}-{interval.high * 100:.0f}]"


def _table(title: str, rows: dict[str, list[Grade]]) -> str:
    labels = [*RATES, "cost µ$"]
    header = f"{title:<22}{'runs':>5}" + "".join(f"{label:>17}" for label in labels)
    lines = [header]
    for name, grades in rows.items():
        cells = totals(grades)
        row = "".join(f"{_cell(label, cells[label]):>17}" for label in labels)
        lines.append(f"{name:<22}{len(grades):>5}{row}")
    return "\n".join(lines)


def format_report(grades: list[Grade]) -> str:
    """One table per model, then one per model broken down by trap kind."""
    parts = [_table("model", by_model(grades))]
    parts += [
        _table(f"{model}: trap", by_trap_kind(rows)) for model, rows in by_model(grades).items()
    ]
    return "\n\n".join(parts)
