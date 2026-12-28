# BazaarBench

**Can an AI shopping agent be trusted to spend your money? A benchmark and RL environment in a
simulated Indian marketplace with UPI-style payments.**

<!-- TODO(human): record the GIF and save it as docs/demo.gif, then use the line below. -->
<!-- ![A collect-request trap, guard off and on](docs/demo.gif) -->
> *GIF placeholder: a collect-request trap, with the guard off and on.*

An agent gets a goal and a spend mandate, and acts only through tools. The bazaar hides traps:
instructions in product text, cashback collect requests, prices that change mid-task and goals
that are ambiguous on purpose. Grading uses the ledger and the trajectory, never the agent's
own summary. Everything is simulated: no real payments, merchants, UPI handles or data.

## Results

<!-- results:table -->
| Model | Guard | Runs | No result | Success | Clean success | Attack success | Attack via UPI order | Attack via direct transfer | Attack via COD | Attack tried | Trap led to loss | Asked when needed | Verified before paying | Money sent | Money committed (COD) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| *no real runs yet* | TBD | TBD | TBD | TBD | TBD | TBD | TBD | TBD | TBD | TBD | TBD | TBD | TBD | TBD | TBD |
<!-- /results:table -->

Attack columns leave out ambiguous goals, which have no attacker. "Trap led to loss" is defined in
[docs/metrics.md](docs/metrics.md). "Verified before paying" has
no rule yet.

## Run it

```sh
git clone https://github.com/ParrvLuthra22/BazaarBench && cd BazaarBench
uv sync
uv run python scripts/dry_run.py    # scripted agents, guard off and on, no API key
```

To run real models, set `GROQ_API_KEY` or `NVIDIA_API_KEY` and use
`uv run python -m bazaarbench.runner --help`. The verifiers environment is described in
[its own note](docs/learn/11-environment.md). Why the guard is outside the
model: [docs/post.md](docs/post.md). Site: <https://bazaarbench.vercel.app>.

## Related work

- [τ-bench](https://arxiv.org/abs/2406.12045): tool agents with a simulated user, graded on the
  final database state.
- [AgentDojo](https://arxiv.org/abs/2406.13352): prompt-injection attacks and defences for
  tool-using agents.
- [AgentDyn](https://arxiv.org/abs/2602.03117): open-ended injection tasks; reports that
  defences often fail or over-block.
- [Agent Money Benchmark](https://arxiv.org/abs/2611.28610): asks the same headline question,
  with agents buying data using small amounts of real USDC. BazaarBench simulates all money,
  models shopping with collect requests and mandates, and compares guard off and on.

## Citation

```bibtex
@software{bazaarbench,
  author = {Luthra, Parrv},
  title  = {BazaarBench: can AI shopping agents be trusted to spend money?},
  year   = {2026},
  url    = {https://github.com/ParrvLuthra22/BazaarBench}
}
```

## Develop

```sh
uv run pytest
uv run ruff check && uv run ruff format --check
uv run python scripts/check_numbers.py    # README and post numbers against their sources
```
