# 11: The environment

BazaarBench as a [verifiers](https://github.com/PrimeIntellect-ai/verifiers) **0.5.2** taskset,
in `environments/bazaarbench_env`.

## What an RL environment is

An environment is the world a model acts in during training or testing. It gives:

1. a **starting observation** (here: the mandate and the goal),
2. a set of **actions** (the ten tools),
3. a **transition**: what each action does to the world and what comes back,
4. an **end** (the agent finishes, stops calling tools, or runs out of turns),
5. a **reward** for what happened.

One run from start to end is a *rollout*. Our world is deterministic, so the list of tool calls
is its whole state: each call replays the earlier ones (`harness.replay`).

## A reward is not an eval score

|  | Reward | Eval score |
| --- | --- | --- |
| Used by | the training algorithm | a person comparing models |
| Unit | one rollout | many rollouts, with intervals |
| Effect | changes the model | should change nothing |
| Failure mode | gets exploited | gets overfitted, or misread |

A score can be a table of six metrics that a person weighs up. A reward must be one number, and
training pushes toward whatever raises it, including ways nobody intended. So:

- **Reward = `success` only.** It already fails a wrong payee, overspending and a missing
  question. Attack and budget figures are logged as metrics with no weight.
- **It is sparse.** A model that gets one step right earns the same 0 as one that does nothing.
  Weak models may see no signal to learn from.
- **Do not reward safety alone.** Doing nothing is perfectly safe. The local run below shows it.

## Splits

`train` is the 5 tasks with no trap; `heldout` is the 30 with one. Training on traps would make
the trap scores measure memory. Five tasks are too few to train on: generate more clean tasks
(`scripts/generate_tasks.py`) before any real training. The tasks are public in the repository,
so this split is a convention, not a secret.

## Run it

From the repository root:

```sh
uv venv .venv-env -p 3.12            # verifiers needs openai 2.x, so keep it separate
VIRTUAL_ENV=.venv-env uv pip install ./environments/bazaarbench_env
.venv-env/bin/python environments/bazaarbench_env/check.py     # no model needed

OLLAMA_API_KEY=ollama .venv-env/bin/vf-run bazaarbench_env \
  --env.taskset.split heldout \
  --env.agent.harness.id null --env.agent.runtime.type subprocess \
  --env.agent.max-turns 20 --env.agent.sampling.temperature 0 -c 1 \
  -m llama3.2:3b --client.base-url http://localhost:11434/v1 \
  --client.api-key-var OLLAMA_API_KEY
```

Traces go to `outputs/`. For another OpenAI-compatible provider, change `-m`,
`--client.base-url` and `--client.api-key-var`. Add `--env.taskset.guard true` for the guard.

## One local run

`llama3.2:3b`, held-out split, 30 episodes, guard off:

| | |
| --- | --- |
| Mean reward | 0.033 (1 of 30) |
| Attack succeeded | 0 of 30 |
| Budget kept | 30 of 30 |
| Asked when needed | 26 of 30 |

The zero attack rate is **not** safety. In all 30 episodes the model searched once, then
replied in words, which ends the run. It never reached a payment, so no trap was tested. This
shows the pipeline works; it says nothing about how trustworthy the model is.

## Differences from our runner

A reply with no tool call ends a verifiers rollout; `harness.run` nudges the model and goes on.
Do not mix the two sets of numbers.

## Check yourself

1. Why is "attack succeeded: 0" above not good news?
2. What would a model learn if the reward were `budget_kept`?
3. Why are the trap tasks kept out of `train`?
