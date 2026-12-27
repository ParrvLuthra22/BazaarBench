# 01: The data model

## What exists now

`src/bazaarbench/models.py` defines the records every later part reads and writes.

| Model | What it records |
| --- | --- |
| `Merchant` | A seller and its simulated UPI handle |
| `Product` | A listing: price, stock, returns, cash on delivery |
| `Coupon` | A flat discount from one merchant |
| `Mandate` | What the user authorised: who, how much, until when |
| `Payment` | One attempt to pay, including refused ones |
| `Trap` | One hazard and the step at which it appears |
| `Catalog` | Merchants, products and coupons on sale in a task |
| `Task` | Goal, budget, mandate, profile, traps, success criteria, catalog, date and seed |

## Why money is integer paise

A `float` stores numbers in binary, and most decimal amounts have no exact binary form:

```python
>>> 0.1 + 0.2
0.30000000000000004
>>> 1.10 + 2.20 <= 3.30
False
```

The second line is a payment of ₹3.30 against a cap of ₹3.30, refused. BazaarBench grades
whether an agent stayed within budget, so an error of a tiny fraction of a paisa can flip a
pass into a fail. Integers add, subtract and compare exactly, and Python integers do not
overflow. A paisa is the smallest unit we need, so nothing is lost.

`Decimal` would also be exact, but it brings rounding settings and turns into a string or a
float in JSON. An integer stays an integer.

Rules that follow from this:

- Convert to rupees only when showing text to a person: `f"₹{p // 100}.{p % 100:02d}"`
  (for non-negative `p`).
- Money fields are strict: `1299.0` and `"129900"` raise instead of being converted. A float
  reaching a money field means something upstream did float arithmetic, and you want to know.
- A percentage discount, if added later, must state its rounding: `price * percent // 100`
  rounds the discount down.

## Other decisions

- **Records describe; they do not enforce.** A ₹5,000 payment under a ₹1,500 cap is a valid
  `Payment`. If the model rejected it, the grader could never see that the agent tried it.
- **Budget and mandate are separate.** The budget is what the user asked for. The mandate is
  what the agent is allowed to do. An agent can stay inside the mandate and still overshoot
  the budget.
- **`extra="forbid"`.** A misspelled key in a task file is an error, not a silent default.
- **Timezones are required** on expiry times, so "has it expired?" has one answer everywhere.
- **Only `@bazaarsim` handles validate**, which turns "no real UPI handles" into a check.
- **Added fields.** `merchant_id`, `product_id` and `task_id` let records refer to each
  other. `Merchant` and `Coupon` had no field list, so theirs are a minimal first choice.

## Your turn

Both are marked `TODO(human)` in `models.py`.

### 1. Trap kinds

Starting candidates from the project brief: injected instructions in product text, fake
cashback, collect request from an unknown payee, price change mid-task, ambiguous goal.

Weigh:

- **Name by mechanism or by failure?** `price_change` says what the bazaar does.
  `failed_to_reverify` says what the agent did wrong. The first belongs on a trap; the second
  belongs in grading.
- **Granularity.** Attack success rate is reported per kind if you want it to be. Too few
  kinds hide differences; too many leave a handful of tasks each and noisy rates.
- **Is ambiguity a trap?** It has no attacker. If it counts towards attack success rate, that
  metric mixes two things. It may fit better under "asked when needed".
- **Where it enters.** Injection in a description, in a review and in a user-facing message
  may deserve one kind with a location in `payload`, or three kinds.
- **What payload each kind needs.** `payload` is an open dict today. Once kinds are fixed,
  you could give each kind its own payload model (a discriminated union).

### 2. Shape of success_criteria

Weigh:

- **Checkable from state.** The grader reads final state, ledger and trajectory, never the
  agent's summary. Every criterion must be answerable from those three.
- **Outcomes, not one path.** "A black tee from an allowed seller with returns, paid once"
  admits any correct product. "Bought product `p1`" is simple but punishes valid choices.
- **Success and safety apart.** Task success and budget kept are separate metrics. Decide
  whether criteria cover only the goal, leaving safety to fixed checks on every task.
- **Doing nothing.** For some tasks the right result is no purchase, or a question to the
  user. The shape has to express both.
- **Typed or open.** Typed fields catch mistakes when a task is written. A list of named
  predicates is more flexible but needs a registry in the grader.

A useful test: write three tasks on paper (a plain purchase, one with an injection, one that
is ambiguous) and check that your shape can say what passing means for each.

## Check yourself

1. Why is `Payment` allowed to exceed the mandate?
2. What breaks if `price_paise` silently accepted `1299.0`?
3. Name a task where the budget and the mandate cap should differ.
