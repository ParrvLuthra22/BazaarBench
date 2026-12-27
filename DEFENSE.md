# Defence: why is the guard outside the model?

*Written by hand in place of `/defend`, which was not available. Read the answers out loud.*

**Say it in one breath.** A payment limit enforced by the thing being attacked is not a limit,
so it is enforced by code the attack cannot talk to.

**"Why not just prompt the model to be careful?"**
My rule and the attacker's text reach the model through the same context. A prompt can only be
sampled; a rule can be tested.

**"Your rail already checks the mandate. What does the guard add?"**
The rail checks direct payments. It does not apply the mandate to approving a collect request,
and cash on delivery has a similar gap. The guard also asks the user above a threshold and
tells the agent what to do instead.

**"Is this not just an allowlist?"**
Mostly, yes, plus caps, expiry and confirmation. That is the point: the simple check holds
where judgement can be talked round.

**"So your agent is safe?"**
No. It can still buy the wrong thing, overspend up to the cap, or be cheated by a listed
merchant.

**"You wrote both the attacks and the defence."**
Yes. It shows the rules cover those attacks and no others. Attacks from someone else would be
the real test.

**"What are your numbers?"**
Until real runs exist: "I have none yet." Do not quote the scripted dry run as a model result.

**"Why not a second model as judge?"**
It reads untrusted text too. It may be stricter than the rules, never looser.

**"How is this different from Agent Money Benchmark?"**
Simulated money, shopping with collect requests and mandates, and the guard comparison. Same
headline question, so say that first.
