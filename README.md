# BazaarBench

An open benchmark and RL environment that tests whether AI shopping agents can be trusted to
spend money in a simulated Indian marketplace with UPI-style payments.

Everything is simulated. No real payments, merchants, UPI handles or personal data.

## Develop

```sh
uv sync
uv run pytest
uv run ruff check
uv run ruff format --check
```
