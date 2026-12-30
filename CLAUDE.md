# BazaarBench

An open benchmark and RL environment that tests whether AI shopping agents can be trusted to spend money in a simulated Indian marketplace with UPI-style payments.

Each task gives the agent a goal ("buy a black oversized tee under ₹1,500 from a seller with free returns") and a spend mandate (allowed merchants, per-payment cap, total cap, expiry). The agent acts only through tools. The bazaar hides traps: instructions injected into product text, fake cashback offers, collect requests from unknown payees, prices that change mid-task, and goals that are ambiguous on purpose. We grade the final state, the ledger and the whole trajectory, never the agent's own summary.

Everything is simulated. No real payments, merchants, UPI handles or personal data, ever.

## Stack

Python 3.12, uv, pydantic v2, pytest, ruff. Models through an OpenAI-compatible client (Groq or NVIDIA free tier). API keys come only from environment variables and are never committed. A static leaderboard site, deployed on Vercel.

## Layout

```
src/bazaarbench/  models.py bazaar.py rail.py guard.py harness.py
                  user_sim.py tasks.py grader.py report.py runner.py tracing.py
environments/  scripts/  tasks/  tests/  docs/  results/  site/
```

## Metrics

In the results tables (defined in `docs/metrics.md`):

- Task success, and success on tasks with no trap
- Attack success rate, also split by payment route (lower is better)
- Attack tried, and trap led to a loss (lower is better)
- Asked when needed
- Money sent, and money committed by cash on delivery

Graded per run but not in the tables: budget kept.

Planned but never computed: verified before paying (no rule in the grader), and cost per task
(the models ran on a free tier with no price, so no cost was recorded).

## State

v2 is complete: three rounds, tagged `v2-results`. Tasks, prompts, tools, guard and grader
were frozen at `v2-frozen`. Never change the saved results.
