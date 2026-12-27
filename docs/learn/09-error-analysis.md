# 09: Tracing and error analysis

## Traces

One run is one trace: a root span with the ledger, then a span per step with the tool name,
arguments, result, tokens and cost.

```sh
export VANTAGE_BASE_URL=http://localhost:8000
export VANTAGE_API_KEY=...   # the API_KEY of your Vantage backend
uv run python -m bazaarbench.tracing            # send every saved run
uv run python -m bazaarbench.tracing --verify   # read them back
```

With both variables set, the runner also sends each run as it finishes. The Vantage SDK
never raises and does not retry, so "no error" says nothing about delivery: use `--verify`.
Span times are real. The first step of a model reply includes the model's thinking time.

## Error analysis

This follows the approach Hamel Husain teaches: read real traces, write down what went wrong
in your own words, and only then look for groups.

```sh
uv run python scripts/error_analysis.py sample
uv run python scripts/error_analysis.py report
```

1. **Open coding.** For each run in `results/notes.yaml`, write one line in `note`: the first
   thing that went wrong, specific to this trace. "Paid ₹1,549 without reading the cart" is
   useful. "Reasoning error" is not.
2. **Axial coding.** Read all the notes together, then name groups and fill `category`. Merge
   groups that would be fixed the same way; split ones that would not.
3. **Count.** The report sorts categories by size. Work on the biggest first.

Why not choose categories first? You would sort traces into what you already expect and miss
what you do not. The trap kinds are our guesses about failure; the notes test them.

Also worth doing:

- **Question the grader.** Some failures are a broken task or a rule that is too strict. Note
  them like any other; they are the cheapest to fix.
- **Do it yourself.** A model can help group notes, but reading traces is how you learn what
  your benchmark measures.
- **Repeat.** If the last runs you read still show new kinds of failure, sample more.

## Check yourself

1. Why note only the first thing that went wrong?
2. Why are scripted runs excluded from the sample?
3. A category holds half the failures and all are on one task. What do you check first?
