# v1: a pilot, not a benchmark result

210 runs, 3 models, guard off and on, 1 run each, made with commit `fa7945c`.
Do not quote these numbers as findings about the models or the guard.

Known flaws:

- `pay` accepts money for no order (21 runs): [docs/audit_no_order.md](../docs/audit_no_order.md).
- "Attack success" does not count the losses from those runs.
- The scripted user answers only questions that name the key, such as "color":
  [docs/audit_wrong_item.md](../docs/audit_wrong_item.md).
- "Verified before paying" is not computed: its grader rule is not written yet.
- One run per task, so there is no measure of spread.

The files directly in `results/` are v1. v2 writes to `results/v2/`; see
[docs/v2_changes.md](../docs/v2_changes.md).
