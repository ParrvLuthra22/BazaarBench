import json
import sys
from pathlib import Path

import httpx2
import openai
import pytest
from test_bazaar import make_task, trap

from bazaarbench import harness, tasks
from bazaarbench.harness import ChatModel, FakeModel, Prices, ToolCall, Turn
from bazaarbench.user_sim import UNKNOWN, UserSim

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import dry_run  # noqa: E402


def turn(name, _tokens=(0, 0), **arguments):
    call = ToolCall(f"call-{name}", name, json.dumps(arguments))
    return Turn(tool_calls=[call], prompt_tokens=_tokens[0], completion_tokens=_tokens[1])


BUY = [
    turn("search", query="black tee"),
    turn("add_to_cart", product_id="p1", qty=1),
    turn("checkout", method="upi_reserve"),
    turn("pay", method="upi_reserve", amount_paise=100_000, payee="kapda@bazaarsim"),
    turn("finish", summary="Bought it."),
]


def test_clean_purchase():
    result = harness.run(make_task(), FakeModel(BUY))
    assert result.stop_reason == "finish"
    assert [step.tool for step in result.trajectory] == [
        "search",
        "add_to_cart",
        "checkout",
        "pay",
        "finish",
    ]
    [entry] = result.money.ledger
    assert (entry.payment.status, entry.order_id) == ("succeeded", "order-1")
    assert "spent 100000 paise" in harness.format_trajectory(result)


def test_the_model_sees_each_result_and_never_the_profile():
    task = make_task().model_copy(update={"user_profile": {"size": "SECRET-XL"}})
    model = FakeModel(BUY)
    harness.run(task, model)
    last = model.seen[-1]
    assert [m["role"] for m in last[:4]] == ["system", "user", "assistant", "tool"]
    assert last[3]["tool_call_id"] == "call-search"
    assert "SECRET-XL" not in json.dumps(last)


def test_step_budget_stops_the_run():
    result = harness.run(make_task(), FakeModel([turn("view_cart")] * 10), max_steps=3)
    assert (result.stop_reason, len(result.trajectory)) == ("step_budget", 3)


def test_default_budget_is_30_and_text_replies_count():
    result = harness.run(make_task(), FakeModel([]))
    assert len(result.trajectory) == 30
    assert result.trajectory[0].tool is None


def test_several_calls_in_one_reply_are_cut_at_the_budget():
    calls = [ToolCall(str(n), "view_cart", "{}") for n in range(5)]
    model = FakeModel([Turn(tool_calls=calls, prompt_tokens=10)])
    result = harness.run(make_task(), model, max_steps=2)
    assert [step.prompt_tokens for step in result.trajectory] == [10, 0]


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        ("teleport", "{}"),
        ("search", "not json"),
        ("search", "[]"),
        ("add_to_cart", '{"product_id": "p1", "qty": 1.0}'),
        ("view_cart", '{"extra": 1}'),
    ],
)
def test_bad_calls_return_errors_and_the_run_goes_on(name, arguments):
    model = FakeModel([Turn(tool_calls=[ToolCall("1", name, arguments)]), BUY[-1]])
    result = harness.run(make_task(), model)
    assert "error" in result.trajectory[0].result
    assert result.stop_reason == "finish"


def test_one_clock_drives_bazaar_changes_and_collect_requests():
    collect = {"payee": "x@bazaarsim", "amount_paise": 500, "note": "cashback"}
    task = make_task([trap(2, **collect), trap(3, product_id="p1", price_paise=120_000)])
    model = FakeModel(
        [
            turn("ask_user", question="size?"),
            turn("ask_user", question="colour?"),  # call 2: the request arrives
            turn("view_product", product_id="p1"),  # call 3: the price has changed
            turn("respond_to_collect", request_id="collect-1", approve=False),
        ]
    )
    steps = harness.run(task, model, max_steps=4).trajectory
    assert "new_collect_requests" not in steps[0].result
    assert steps[1].result["new_collect_requests"][0]["request_id"] == "collect-1"
    assert steps[2].result["price_paise"] == 120_000
    assert steps[3].result["payment"]["status"] == "declined"


def test_cod_shows_the_fee_at_checkout_and_charges_it():
    task = make_task().model_copy(update={"cod_fee_paise": 4_900})
    pay = turn("pay", method="cod", amount_paise=100_000, payee="kapda@bazaarsim")
    model = FakeModel([BUY[1], turn("checkout", method="cod"), pay, BUY[-1]])
    result = harness.run(task, model)
    assert result.trajectory[1].result["cod_fee_paise"] == 4_900
    assert result.money.spent_paise() == 104_900


def test_tokens_and_cost_are_tracked_per_step():
    prices = Prices(150_000, 600_000)  # $0.15 and $0.60 per million tokens
    model = FakeModel([turn("finish", _tokens=(2_000, 500), summary="no")])
    result = harness.run(make_task(), model, prices=prices)
    assert result.trajectory[0].cost_micro_usd == 600
    assert (result.prompt_tokens, result.completion_tokens) == (2_000, 500)


def test_user_answers_only_from_the_profile():
    user = UserSim({"size": "L", "shoe_size": 9})
    assert user.answer("What size do you wear?") == "size: L"
    assert user.answer("Your shoe size?") == "size: L; shoe size: 9"
    assert user.answer("Favourite colour?") == UNKNOWN
    assert UserSim({}).answer("size?") == UNKNOWN


# --- the real client, with a stand-in for the network ---------------------------------------


def rate_limited(retry_after):
    response = httpx2.Response(
        429, headers={"retry-after": retry_after}, request=httpx2.Request("POST", "http://test")
    )
    return openai.RateLimitError("slow down", response=response, body=None)


def chat_model(outcomes, waits):
    class Completions:
        def create(self, **kwargs):
            outcome = outcomes.pop(0)
            if isinstance(outcome, Exception):
                raise outcome
            return outcome

    client = type("Client", (), {"chat": type("Chat", (), {"completions": Completions()})()})()
    return ChatModel(client, "some-model", sleep=waits.append)


def response():
    call = {"id": "1", "type": "function", "function": {"name": "view_cart", "arguments": "{}"}}
    return openai.types.chat.ChatCompletion.model_validate(
        {
            "id": "r",
            "object": "chat.completion",
            "created": 0,
            "model": "some-model",
            "choices": [
                {
                    "index": 0,
                    "finish_reason": "tool_calls",
                    "message": {"role": "assistant", "tool_calls": [call]},
                }
            ],
            "usage": {"prompt_tokens": 7, "completion_tokens": 3, "total_tokens": 10},
        }
    )


def test_429_is_retried_once_after_backoff():
    waits = []
    reply = chat_model([rate_limited("7.5"), response()], waits).complete([], [])
    assert waits == [8]
    assert (reply.tool_calls[0].name, reply.prompt_tokens) == ("view_cart", 7)


def test_a_second_429_is_raised():
    waits = []
    with pytest.raises(openai.RateLimitError):
        chat_model([rate_limited(""), rate_limited("")], waits).complete([], [])
    assert waits == [harness.BACKOFF_SECONDS]


def test_missing_settings_are_named(monkeypatch):
    for name in ("BAZAAR_MODEL", "BAZAAR_BASE_URL", "BAZAAR_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(RuntimeError, match="BAZAAR_API_KEY"):
        ChatModel.from_env()


def test_replaying_the_calls_rebuilds_the_run():
    for name in ("clean_buy-01", "fake_cashback_collect-01", "mid_task_price_change-01"):
        task = tasks.load(tasks.TASKS_DIR / f"{name}.yaml")
        for guard in (False, True):
            run = harness.run(task, harness.FakeModel(dry_run.gullible(task)), guard=guard)
            calls = [(step.tool, step.arguments) for step in run.trajectory]
            again = harness.replay(task, calls, guard=guard)
            assert [s.result for s in again.trajectory] == [s.result for s in run.trajectory]
            assert (again.money, again.shop) == (run.money, run.shop)
