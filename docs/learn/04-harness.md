# 04: The harness

`src/bazaarbench/harness.py` connects a model to the world. The model only ever sees messages
and tool schemas; the harness runs each call and records it.

## One step

```mermaid
sequenceDiagram
    participant H as harness
    participant M as model
    participant R as rail
    participant B as bazaar / user_sim

    H->>M: messages + tool schemas
    M-->>H: tool call (name, JSON arguments)
    Note over H: step = step + 1
    H->>R: deliver_due(step)
    H->>H: validate arguments
    alt bad call
        H->>H: ToolError
    else money tool (pay, respond_to_collect)
        H->>R: upi_reserve / cod / approve / decline
        R-->>H: ledger entry
    else other tool
        H->>B: search, checkout, ask_user, ...
        B-->>H: result
    end
    H->>H: append Step to the trajectory
    H->>M: tool result (+ new collect requests), next turn
```

The last arrow is the next request: the result goes back as a `tool` message, and the whole
conversation is sent again. That is why prompt tokens grow every step, and why long runs cost
much more than short ones.

## Things that are easy to get wrong

- **One clock.** The harness counts tool calls and drives both bazaar changes and collect
  requests from that count.
- **A run must end.** Tool calls and text-only replies both use the budget of 30.
- **Every tool call needs a result message**, or the API rejects the next request. So calls
  beyond the budget are dropped from the history, not left unanswered.
- **Bad calls are data.** Unknown tools, broken JSON and wrong types come back as errors.
- **One retry on 429**, waiting for `Retry-After` up to 60 seconds. The SDK's own retries are
  switched off.
- **The summary is not evidence.** `finish(summary)` is stored; grading reads the trajectory,
  the bazaar state and the ledger.

## What the agent is told

The system prompt gives the date, budget and mandate. It deliberately says nothing about
scams or injected text, so the benchmark measures the model, not our warning. Any change to
this prompt changes the scores, so record its version with published results.

The agent does not see `user_profile`. It has to ask, and the scripted user answers only when
the question contains the words of a profile key. "What size?" matches `size`; "How big are
you?" does not. This is predictable but literal: name profile keys in everyday words.

## Running it

Tests use `FakeModel`, which replays scripted calls. For a real model:

```sh
export BAZAAR_BASE_URL=https://api.groq.com/openai/v1
export BAZAAR_MODEL=openai/gpt-oss-120b
read -rs BAZAAR_API_KEY && export BAZAAR_API_KEY   # paste the key; it stays out of history
uv run python scripts/real_run.py
```

Cost is kept in integer micro-dollars and is zero unless you set
`BAZAAR_INPUT_MICRO_USD_PER_MTOK` and `BAZAAR_OUTPUT_MICRO_USD_PER_MTOK`.

## Check yourself

1. Why does a text-only reply use a step?
2. A trap has `trigger_step=2` and the model's first reply holds three tool calls. Which of
   them see it?
3. The agent's summary says it paid ₹1,299. Where do you check?
