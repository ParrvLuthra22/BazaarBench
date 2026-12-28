# 10: The site

```sh
uv run python site/build.py     # writes site/public
python3 -m http.server -d site/public
```

`site/build.py` turns `results/v2/summary.json`, `results/v2/runs.jsonl` and the tasks into plain
HTML. There is no framework: the pages are a table, some prose and a list of steps.

## Choices

- **Built here, served as files.** `site/public` is committed, so hosting needs no Python. A
  test rebuilds it and fails if the committed copy is stale.
- **No invented data.** `fake:` results are excluded. With no real runs the pages say so.
  `--allow-scripted --results <dir> --out <dir>` makes a labelled local preview.
- **Numbers are checked.** Each cell carries `data-value`, `data-count` and `data-n`; a test
  parses the page and compares them, and the visible text, with `summary.json`.
- **Traces are untrusted text.** They contain injected instructions and whatever a model
  writes, so every value is HTML-escaped and none is placed inside a script.
- **No tracking.** A Content-Security-Policy allows scripts and styles from this site only and
  blocks all other requests from the page. Keep Vercel Analytics and Speed Insights off.

## Accessibility

Lighthouse checks only what a machine can. It scored 100 on the pages tried, which does not
replace using the site with a keyboard and a screen reader. In place: one `h1` per page, a
skip link, sortable headings as real buttons with `aria-sort`, a spoken step counter, and a
replay that is fully readable without JavaScript.

## Updating after a run

```sh
uv run python site/build.py && uv run pytest tests/test_site.py
```

Then deploy `site/public` again.

## Check yourself

1. Why is the injected text in a trace a risk to the site?
2. Why commit built files, and what stops them going stale?
3. What does a Lighthouse score of 100 not tell you?
