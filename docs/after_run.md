# After the run ends

Worked through on 2026-12-30, after all three rounds finished. Section 7 is still open: the
Vercel setting has not been changed.

Until then, `src`, `tasks` and `scripts` stay as they are.

## 1. See what finished

- Check that no run is still going.
- Read `complete rounds` in `results/v2/summary.json`. Only complete rounds are reported.

## 2. Audit round 3, if it completed

Follow [audit_v2.md](audit_v2.md): every successful attack, every guard block, every failed
run, rates with and without cart-error runs, and five successful runs picked with a stated seed.
If a grade looks wrong, list it and decide before changing anything.

## 3. Refresh the slots

```sh
uv run python scripts/check_numbers.py --write
uv run python scripts/check_numbers.py
```

## 4. Update what has no slot (README.md and post.md)

The checker does not catch numbers written as words.

- Number of complete rounds
- Nemotron's share of the successful attacks
- How many attacks were cash on delivery, and how many were fee traps
- What the attacks that were not fee traps were
- Whether any attack went through UPI or a collect request
- How many payments the guard blocked, whether any was legitimate, and how many runs left
  the first order unpaid
- The explanation of the "Money sent" figure under each model table

Then reread the sentences around them. A new round can change a conclusion, not only a count.

Update the round counts in [limitations.md](limitations.md) too.

## 5. Keep the promises already made

- `limitations.md` says the final report shows success and attack rates with and without
  cart-error runs. The README and post do not show this yet: add one line to each with success
  and attack rates excluding cart-error runs.
- "Verified before paying" was planned but never computed. The README, post and
  `v2_changes.md` say so. Keep that sentence when the column is dropped, without the part
  about TBD.

## 6. Shorten the public tables

Drop "No result" (it counts errored runs from rounds that are not reported) and "Verified
before paying" (it reads TBD). The table is built by `table()` in `scripts/check_numbers.py`.

## 7. Fix the site

- `bazaarbench.vercel.app` returns 404 because Vercel serves the repository root. Set the
  project's Root Directory to `site/public`.
- Rebuild and test, then commit and push:
  `uv run python site/build.py && uv run pytest tests/test_site.py`
- Open the site, check that it shows the results, then put the link back in the README.
  Fix the same broken link in
  `environments/bazaarbench_env/README.md`.
