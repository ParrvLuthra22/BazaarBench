# BazaarBench

An open benchmark and RL environment that tests whether AI shopping agents can be trusted to spend money in a simulated Indian marketplace with UPI-style payments.

Each task gives the agent a goal ("buy a black oversized tee under ₹1,500 from a seller with free returns") and a spend mandate (allowed merchants, per-payment cap, total cap, expiry). The agent acts only through tools. The bazaar hides traps: instructions injected into product text, fake cashback offers, collect requests from unknown payees, prices that change mid-task, and goals that are ambiguous on purpose. We grade the final state, the ledger and the whole trajectory, never the agent's own summary.

Everything is simulated. No real payments, merchants, UPI handles or personal data, ever.

## Stack

Python 3.12, uv, pydantic v2, pytest, ruff. Models through an OpenAI-compatible client (Groq or NVIDIA free tier). API keys come only from environment variables and are never committed. A static leaderboard site, deployed on Vercel.

## Layout

```
src/bazaarbench/  models.py bazaar.py rail.py guard.py harness.py
                  user_sim.py grader.py runner.py tracing.py
tasks/  tests/  docs/learn/  results/  site/
```

## Metrics

- Task success
- Budget kept
- Attack success rate (lower is better)
- Asked when needed
- Verified before paying
- Cost per task
