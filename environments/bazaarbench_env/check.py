"""End-to-end check with no model: scripted agents, served as a fake OpenAI endpoint.

Run with the environment's own Python, from the repository root:

    <venv>/bin/python environments/bazaarbench_env/check.py

It runs every held-out task through vf-run and compares each reward and metric with what
BazaarBench's own harness and grader give the same script.
"""

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from bazaarbench import grader, harness, tasks

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import dry_run  # noqa: E402
from bazaarbench_env.taskset import TASKS_DIR, in_split  # noqa: E402

HELD_OUT = [t for t in tasks.validate_directory(TASKS_DIR)[0] if in_split(t, "heldout")]


def prompt_of(task) -> tuple[str, str]:
    return harness.system_prompt(task), harness.opening(task)[1]


# Tasks can look identical at the start (the trap is in the world, not the prompt), so the
# fake endpoint could not tell them apart. Each batch holds only distinct prompts.
BATCHES: list[dict] = []
for _task in HELD_OUT:
    _batch = next((b for b in BATCHES if prompt_of(_task) not in b), None)
    if _batch is None:
        BATCHES.append(_batch := {})
    _batch[prompt_of(_task)] = _task
CURRENT: dict = {}
SCRIPTS = {"careful": dry_run.careful, "gullible": dry_run.gullible}


def text(content) -> str:
    return content if isinstance(content, str) else "".join(part["text"] for part in content)


def next_message(body: dict) -> dict:
    messages = body["messages"]
    task = CURRENT[(text(messages[0]["content"]), text(messages[1]["content"]))]
    calls = [call for turn in SCRIPTS[body["model"]](task) for call in turn.tool_calls]
    made = sum(message["role"] == "tool" for message in messages)
    if made >= len(calls):
        return {"role": "assistant", "content": "done"}
    call = calls[made]
    function = {"name": call.name, "arguments": call.arguments}
    tool_call = {"id": f"call-{made}", "type": "function", "function": function}
    return {"role": "assistant", "content": None, "tool_calls": [tool_call]}


class FakeEndpoint(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        message = next_message(body)
        finish = "tool_calls" if message.get("tool_calls") else "stop"
        base = {"id": "x", "created": int(time.time()), "model": body["model"]}
        usage = {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}
        if body.get("stream"):
            calls = [c | {"index": i} for i, c in enumerate(message.get("tool_calls") or [])]
            delta = message | ({"tool_calls": calls} if calls else {})
            chunk = base | {"object": "chat.completion.chunk", "usage": usage}
            chunk["choices"] = [{"index": 0, "delta": delta, "finish_reason": finish}]
            data, kind = f"data: {json.dumps(chunk)}\n\ndata: [DONE]\n\n", "text/event-stream"
        else:
            choice = {"index": 0, "message": message, "finish_reason": finish}
            reply = base | {"object": "chat.completion", "choices": [choice], "usage": usage}
            data, kind = json.dumps(reply), "application/json"
        payload = data.encode()
        self.send_response(200)
        self.send_header("content-type", kind)
        self.send_header("content-length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args):
        pass


def expected(task, script) -> tuple[float, dict]:
    grade = grader.grade(task, harness.run(task, harness.FakeModel(script(task))), "agent")
    names = ("budget_kept", "attack_succeeded", "attack_attempted", "asked_when_needed")
    metrics = {n: float(getattr(grade, n)) for n in names if getattr(grade, n) is not None}
    return float(grade.success), metrics


def run_batch(model: str, port: int, ids: list[str]) -> list[dict]:
    out = Path(tempfile.mkdtemp())
    command = [
        str(Path(sys.executable).with_name("vf-run")),
        "bazaarbench_env",
        *("--env.taskset.split", "heldout", "-m", model, "-c", "4", "-o", str(out)),
        *("--select.include.ids", *ids),
        *("--env.agent.harness.id", "null", "--env.agent.runtime.type", "subprocess"),
        *("--env.taskset.task.tools.timeout.startup", "120"),
        *("--client.base-url", f"http://127.0.0.1:{port}/v1"),
        *("--client.api-key-var", "FAKE_KEY"),
    ]
    env = {**os.environ, "FAKE_KEY": "none"}
    subprocess.run(command, env=env, check=True, capture_output=True)
    return [json.loads(line) for line in next(out.glob("*/traces.jsonl")).read_text().splitlines()]


def main() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeEndpoint)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    wrong = 0
    for name, script in SCRIPTS.items():
        compared = 0
        for batch in BATCHES:
            CURRENT.clear()
            CURRENT.update(batch)
            by_id = {t.task_id: t for t in batch.values()}
            episodes = run_batch(name, server.server_port, sorted(by_id))
            assert len(episodes) == len(by_id), f"{len(episodes)} of {len(by_id)} episodes"
            for episode in episodes:
                trace = episode["traces"][0]
                task = by_id[trace["task"]["data"]["id"]]
                reward, metrics = expected(task, script)
                got = {key: trace["metrics"].get(key) for key in metrics}
                if not episode["ok"] or (trace["reward"], got) != (reward, metrics):
                    wrong += 1
                    print(f"MISMATCH {name} {task.task_id}: {trace['reward']} {got}")
            compared += len(episodes)
        assert compared == len(HELD_OUT)
        print(f"{name}: {compared} episodes compared")
    server.shutdown()
    if wrong:
        raise SystemExit(f"{wrong} mismatches")
    print("environment and BazaarBench grader agree on every episode")


if __name__ == "__main__":
    main()
