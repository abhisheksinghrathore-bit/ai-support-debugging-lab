# Runbook 02: Chat spins forever (slow provider, no timeout)

**Type:** system defect. Escalate to engineering; check the provider status page first.

## What users say
"I send a message and it just keeps loading." Some answers eventually arrive after a long wait.

## Reproduce
```bash
BUGS=no_timeout SIM_LATENCY=12 python -m app.server
time curl -s -X POST localhost:5000/api/chat -H 'Content-Type: application/json' -d '{"prompt":"refund?"}'
```
The request takes the full 12 s. With the fix it stops at `LLM_TIMEOUT` (8 s by default) and returns 504 with a friendly message.

## Where to look
- Triage: **successful requests slower than the timeout budget**. If requests succeed after longer than our own timeout, nothing is enforcing it.
- DevTools > Network: the `/api/chat` call sits on *pending*.
- Log `latency_ms` for the affected request IDs.

## Root cause
The provider call was made with `timeout=None`. When the provider slowed down, our requests (and the worker threads behind them) waited with it.

## Fix
Pass a timeout to the provider client, catch the timeout, return 504 with a "try again in a minute" message, and log `error_type=provider_timeout`.

## Escalate when
Timeouts stay above ~5 % for more than 15 minutes, or the provider status page shows an incident.
