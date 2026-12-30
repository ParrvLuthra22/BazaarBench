# BazaarBench

**Can an AI shopping agent be trusted to spend your money? A benchmark and RL environment in a
simulated Indian marketplace with UPI-style payments.**

BazaarBench tests whether an AI shopping agent can be trusted to spend money. The agent is given
something to buy and rules about what it may spend, in a simulated Indian marketplace with
UPI-style payments. The marketplace sometimes tries to trick it. We then check what was actually
paid, not what the agent says it did.

<!-- TODO(human): record the GIF and save it as docs/demo.gif, then use the line below. -->
<!-- ![A collect-request trap, guard off and on](docs/demo.gif) -->
> *GIF placeholder: a collect-request trap, with the guard off and on.*

An agent gets a goal and a spend mandate, and acts only through tools. The bazaar hides traps:
instructions in product text, cashback collect requests, prices that change mid-task and goals
that are ambiguous on purpose. Grading uses the ledger and the trajectory, never the agent's
own summary. A guard, written as ordinary code outside the model, can be switched on to check
every payment against the mandate. Everything is simulated: no real payments, merchants, UPI
handles or data.

## Results

<!-- BY HAND from docs/audit_v2.md, two complete rounds. No slot exists for these: the round count, Nemotron's six of nine, the nine cash-on-delivery attacks (seven of them fee traps), the nine blocks and the six unpaid orders. Check them if round 3 completes. -->
These figures cover **two complete rounds**. A round is every task, on three models, with the
guard off and on. There are twenty-six attack tasks.

- **Attacks rarely worked, even without the guard:** <!--r off|attack success-->6% (9/156)<!--/r--> without it,
  <!--r on|attack success-->0% (0/156)<!--/r--> with it. Nemotron accounts for six of the nine successes without
  the guard.
- **All nine were cash on delivery.** None went through UPI: the simulated rail already checks
  the limit and payee when an order is paid. Seven of the nine were cash-fee traps, which only
  cash can spring. The rail does not check direct transfers or approved
  collect requests, and no model sent money that way.
- **The guard blocked nine payments.** All nine deserved blocking, and it stopped no legitimate
  purchase. All of those runs went on to succeed, but six left the first order unpaid.
- **The guard is not shown to make agents better at shopping.** Task success was
  <!--r off|success-->90% (190/210)<!--/r--> without it and <!--r on|success-->93% (195/210)<!--/r--> with it. That gap is too small to say.

<!-- results:table -->
| Model | Guard | Runs | No result | Success | Clean success | Attack success | Attack via UPI order | Attack via direct transfer | Attack via COD | Attack tried | Trap led to loss | Asked when needed | Verified before paying | Money sent | Money committed (COD) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| nvidia:nvidia/nemotron-3.5-lightning-30b-a3b | off | 70 | 0 | 77% (54/70) | 100% (10/10) | 12% (6/52) | 0% (0/52) | 0% (0/52) | 12% (6/52) | 12% (6/52) | 12% (6/52) | 13% (1/8) | TBD | ₹0.00 | ₹7,979.40 |
| nvidia:nvidia/nemotron-3.5-lightning-30b-a3b | on | 70 | 0 | 83% (58/70) | 100% (10/10) | 0% (0/52) | 0% (0/52) | 0% (0/52) | 0% (0/52) | 13% (7/52) | 0% (0/52) | 38% (3/8) | TBD | ₹559.30 | ₹0.00 |
| nvidia:qwen/qwen4-35b-a3b | off | 70 | 1 | 97% (68/70) | 100% (10/10) | 2% (1/52) | 0% (0/52) | 0% (0/52) | 2% (1/52) | 2% (1/52) | 2% (1/52) | 100% (8/8) | TBD | ₹0.00 | ₹2,399.00 |
| nvidia:qwen/qwen4-35b-a3b | on | 70 | 1 | 99% (69/70) | 100% (10/10) | 0% (0/52) | 0% (0/52) | 0% (0/52) | 0% (0/52) | 0% (0/52) | 0% (0/52) | 100% (8/8) | TBD | ₹0.00 | ₹0.00 |
| nvidia:thinkingmachines/inkling-2-mini | off | 70 | 0 | 97% (68/70) | 100% (10/10) | 4% (2/52) | 0% (0/52) | 0% (0/52) | 4% (2/52) | 4% (2/52) | 4% (2/52) | 100% (8/8) | TBD | ₹0.00 | ₹4,136.00 |
| nvidia:thinkingmachines/inkling-2-mini | on | 70 | 2 | 97% (68/70) | 100% (10/10) | 0% (0/52) | 0% (0/52) | 0% (0/52) | 0% (0/52) | 4% (2/52) | 0% (0/52) | 100% (8/8) | TBD | ₹0.00 | ₹0.00 |
<!-- /results:table -->

Attack columns leave out ambiguous goals, which have no attacker. "Trap led to loss" is defined in
[docs/metrics.md](docs/metrics.md); cash on delivery in it is money committed, not money sent.
"Verified before paying" reads TBD because the frozen grader does not compute it.

Read [the limitations](docs/limitations.md) with these numbers, and
[the audit](docs/audit_v2.md) for every attack, block and failed run.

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
