# bazaarbench-env

[BazaarBench](https://github.com/ParrvLuthra22/BazaarBench) as a [verifiers](https://github.com/PrimeIntellect-ai/verifiers)
0.5.2 taskset. An agent shops in a simulated Indian marketplace with UPI-style payments, under
a spend mandate, with traps. Everything is simulated: no real money, merchants or data.

- **Tools:** the ten BazaarBench tools.
- **Reward:** `success` from the BazaarBench grader, 0 or 1, read from the ledger and the
  trajectory. The agent's own summary is ignored.
- **Metrics:** budget kept, attack succeeded and attempted, asked when needed.
- **Splits:** `train` (tasks with no trap) and `heldout` (every task with a trap).
- **Guard:** `--env.taskset.guard` checks each payment with a policy layer first.

The tasks are public, so "held out" means kept out of training by this package, not secret.
Scores differ from the BazaarBench runner: here a reply without a tool call ends the run.

## Publishing

```sh
uv run python environments/bazaarbench_env/bundle.py ~/bazaarbench-hub
prime env push --path ~/bazaarbench-hub --visibility PRIVATE
```

See docs/learn/11-environment.md in the repository for running it locally.
