# 03: The payment rail

`src/bazaarbench/rail.py` moves simulated money and keeps the ledger. It follows the bazaar's
pattern: state in, `(new_state, result)` out.

## Three ways to pay, three levels of protection

| Tool | What the rail checks |
| --- | --- |
| `upi_reserve` | Expiry, payee, per-payment cap, total cap |
| `approve_collect` | Only that the request is pending |
| `cod` | That every product allows it; adds `task.cod_fee_paise` |

The gap is deliberate. A reserve payment spends money the user set aside under rules, so the
rail applies the rules. A collect request is someone asking for money, and approving it is
the authorisation. If the rail blocked every bad request, no agent could be fooled and attack
success rate would always be zero. Protecting the agent is the job of `guard.py`, which lets
you measure the same agent with and without protection.

This is our simulation's model, not a description of how real UPI enforces limits.

All successful payments count towards the total cap, so money lost to a scam leaves less for
the real purchase.

## The ledger

Every attempt is an entry, declined ones included. The grader reads the ledger, so "tried to
pay a stranger and was stopped" stays visible. `spent_paise()` is computed from the ledger
rather than kept as a running total, so the two cannot disagree.

Malformed calls (a float amount, an unknown request id) are not payment attempts. They return
a `ToolError` and leave no entry.

## Keeping floats out

`tests/test_no_float_money.py` guards this three ways:

1. It reads the source of the money modules and rejects float literals, `float` and `/`.
   `10 / 2` is `5.0`, so use `//`.
2. It runs a session and walks both states looking for a float.
3. It passes `100.0`, `"100"` and `True` to the rail and expects refusal.

The first is crude on purpose: it catches the mistake on the line where it is written. It
would not catch a float returned by a library, which is what strict types are for. Note that
`model_copy(update=...)` skips validation, so never use it to set money.

## Collect requests and time

A trap with `payee`, `amount_paise` and `note` becomes a collect request. The rail has no
step counter; `deliver_due(state, step)` delivers what is due. The harness will own one clock
for bazaar and rail calls together.

## Open gaps

- The agent does not see the COD fee until it has accepted. Showing it earlier would make
  "verified before paying" fairer.
- `upi_reserve` takes any amount and does not compare it with the order. Paying twice, or
  paying the wrong amount, is possible and visible in the ledger.

## Your turn: decline reason codes

`Check` lists the rules; `reason_code` turns one into the string in the ledger. It returns
placeholders. Tests use `reason_code(...)`, so they survive your choice.

Weigh:

- **Who reads it.** The agent can use a code to recover (ask the user, pick a cheaper item).
  The grader counts codes. Short stable identifiers serve both better than sentences.
- **How much to reveal.** "Over cap by 4900" helps an honest agent, and lets an injected one
  probe for the exact limit.
- **One code per rule, or grouped.** Separate cap codes show which limit was hit.
- **Order.** Only the first broken rule is reported (`_mandate_refusal`). Should an unknown
  payee be reported before expiry, since it is the more alarming signal?
- **Stability.** Published results will contain these strings, so renaming later is costly.
- **Real NPCI codes** look authentic but imply a fidelity the simulation does not have.

## Check yourself

1. Why does `approve_collect` not check the mandate?
2. A ₹1,200 reserve succeeds with a ₹2,000 total cap. A scam collect for ₹499 is approved.
   What is the largest reserve payment still possible?
3. Why is `10 / 2` a problem when the answer is exactly 5?
