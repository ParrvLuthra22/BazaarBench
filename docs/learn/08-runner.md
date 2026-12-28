# 08: The runner

```sh
export GROQ_API_KEY=... NVIDIA_API_KEY=...   # in your own terminal; never commit them
uv run python -m bazaarbench.runner --plan --model groq:openai/gpt-oss-120b@330000/710000
uv run python -m bazaarbench.runner --rpm 8 \
    --model groq:openai/gpt-oss-120b@330000/710000 --model nvidia:z-ai/glm-5.3-flash
```

It writes `results/v2/runs.jsonl` (one finished run per line, with its trace),
`results/v2/summary.json` and `results/v2/summary.md`.

## Resuming

A run is identified by model, task, guard, repeat number and a fingerprint of the task, system
prompt and tool schemas. If that line exists it is skipped. Failed runs are not written, so
the next invocation retries them. A half-written line from a killed process is ignored.

The fingerprint does not see code changes. After changing the bazaar, rail or guard, move
`runs.jsonl` aside and run again.

Grades are not stored. They are computed from the trace each time, so when you write
`check_before_paying`, it applies to runs you already have.

## Limits

- **Two at a time.** Only the main thread writes the file.
- **Pacing.** `--rpm` spaces each model's requests. Free tiers also limit tokens per minute,
  so set it well below the request limit.
- **Giving up.** Three failures in a row drop a model for this invocation. A run that fails
  halfway has still used quota.
- **Cost cap.** Default $1, counted from list prices over everything in the file. A model
  given without a price costs nothing as far as the cap knows, and shows `-` in the table.
- **Order.** A full pass over all models and both guard settings finishes before repeat 2, so
  an interrupted run still compares like with like.

## Repeats

Start with one. The model is called at temperature 0, so repeats will often agree, and three
runs of one task are not three independent pieces of evidence.

## Checking the table

`uv run python scripts/check_runner.py results/v2/runs.jsonl` samples five runs, prints the raw
ledger and questions without using the grader, and prints the table for just those five.
Count by hand and compare.

## What surprised me

**Not written yet: no real model has been run.** Three failures will be quoted from
`results/v2/runs.jsonl` once there are traces. Scripted runs are not evidence of anything a
model does.

## Check yourself

1. Why store traces instead of grades?
2. You fix a bug in the guard. What happens on the next run, and what should you do?
3. Why finish all of repeat 1 before starting repeat 2?
