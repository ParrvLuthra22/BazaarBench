"""Send runs to Vantage: one trace per run, one span per step.

    python -m bazaarbench.tracing [results/runs.jsonl] [--verify]

Off unless VANTAGE_API_KEY and VANTAGE_BASE_URL are both set (the project is VANTAGE_PROJECT,
default "bazaarbench"). The base URL is never defaulted, so traces only go where you said.

Ids are derived from the run, so sending the same run twice adds nothing. The SDK drops
spans silently when the backend fails; `--verify` reads them back.
"""

import argparse
import json
import os
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

import httpx
from vantage import SpanCreate, VantageClient

_NAMESPACE = uuid.uuid5(uuid.NAMESPACE_URL, "https://github.com/ParrvLuthra22/BazaarBench")
_RUN_FIELDS = ("model", "task_id", "guard", "rep", "fingerprint")


def trace_id(record: dict) -> uuid.UUID:
    return uuid.uuid5(_NAMESPACE, json.dumps([record[name] for name in _RUN_FIELDS]))


def _time(text: str) -> datetime:
    return datetime.fromisoformat(text) if text else datetime.now(UTC)


def spans(record: dict) -> list[SpanCreate]:
    """A root span for the run, then one child per step. Cost sits on the steps only."""
    trace = trace_id(record)
    root = uuid.uuid5(trace, "run")
    steps = record["trajectory"]
    children = []
    for step in steps:
        error = step["result"].get("error") or step["result"].get("blocked")
        children.append(
            SpanCreate(
                span_id=uuid.uuid5(trace, str(step["number"])),
                trace_id=trace,
                parent_span_id=root,
                name=step["tool"] or "(no tool call)",
                start_time=_time(step["started_at"]),
                end_time=_time(step["ended_at"]),
                attributes={
                    "step": step["number"],
                    "arguments": step["arguments"],
                    "result": step["result"],
                    "cost_micro_usd": step["cost_micro_usd"],
                },
                status="error" if error else "ok",
                error_message=error,
                model=record["model"],
                input_tokens=step["prompt_tokens"],
                output_tokens=step["completion_tokens"],
                cost_usd=step["cost_micro_usd"] / 1_000_000 if record["priced"] else None,
            )
        )
    run = SpanCreate(
        span_id=root,
        trace_id=trace,
        name=f"{record['task_id']} guard={'on' if record['guard'] else 'off'}",
        start_time=children[0].start_time if children else _time(""),
        end_time=children[-1].end_time if children else _time(""),
        attributes={
            **{name: record[name] for name in _RUN_FIELDS},
            "stop_reason": record["stop_reason"],
            "agent_summary": record["summary"],
            "ledger": record["money"]["ledger"],
        },
    )
    return [run, *children]


def client_from_env() -> VantageClient | None:
    key, url = os.environ.get("VANTAGE_API_KEY"), os.environ.get("VANTAGE_BASE_URL")
    if not (key and url):
        return None
    project = os.environ.get("VANTAGE_PROJECT", "bazaarbench")
    return VantageClient(api_key=key, base_url=url, project=project)


def send(client: VantageClient, record: dict) -> None:
    for span in spans(record):
        client.submit(span)


def missing(records: list[dict], http: httpx.Client) -> list[str]:
    """Runs that are not in Vantage with all their spans."""
    found = []
    for record in records:
        response = http.get(f"/traces/{trace_id(record)}")
        expected = len(record["trajectory"]) + 1
        got = len(response.json()["spans"]) if response.status_code == 200 else 0
        if got != expected:
            found.append(
                f"{record['model']} {record['task_id']} guard={record['guard']}: "
                f"{got}/{expected} spans (HTTP {response.status_code})"
            )
    return found


def main() -> None:
    from bazaarbench import runner  # runner imports this module

    parser = argparse.ArgumentParser(prog="python -m bazaarbench.tracing")
    default = runner.RESULTS_DIR.joinpath("runs.jsonl")
    parser.add_argument("runs", nargs="?", type=Path, default=default)
    parser.add_argument("--verify", action="store_true", help="only read back; send nothing")
    args = parser.parse_args()
    client = client_from_env()
    if client is None:
        sys.exit("set VANTAGE_API_KEY and VANTAGE_BASE_URL")
    records = list(runner.load_records(args.runs).values())
    if not records:
        sys.exit(f"no runs in {args.runs}")
    if not args.verify:
        for record in records:
            send(client, record)
        client.shutdown(timeout=60)
    headers = {"Authorization": f"Bearer {client.api_key}"}
    with httpx.Client(base_url=client.base_url, headers=headers, timeout=30) as http:
        lost = missing(records, http)
    print("\n".join(lost[:20]))
    print(f"{len(records) - len(lost)}/{len(records)} runs are complete in Vantage")
    sys.exit(1 if lost else 0)


if __name__ == "__main__":
    main()
