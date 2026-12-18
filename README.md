# AI Support Debugging Lab

A small AI help-centre chat app with five realistic bugs planted in it, and the tools I use to find them: request telemetry, a triage report, and a runbook for each issue.

I built this to practise the support engineering loop on an AI product: take a user report, reproduce it, find the root cause, decide whether it's UX friction, a model or prompt problem, or a real system defect, then fix it or escalate it with the evidence.

Built with Python, Flask, SQLite and the OpenAI API (or an offline simulated model).

## The app

- `/` is a simple chat page for "Acme Cloud" help questions (refunds, seats, exports, passwords).
- `/api/chat` retrieves the matching help article, sends it to the model with a system prompt, and returns the answer.
- `/api/support/requests?user_id=...` is the support tool view of one user's recent requests.
- Every request is logged to SQLite (`requests` table: request ID, user, status, latency, error type, prompt, answer, context, and a `grounded` flag) and as a JSON log line.

`grounded` is a cheap hallucination check: every number in the answer has to appear in the help article that was retrieved for it.

## The five bugs

| # | Bug (`BUGS=` flag) | What the user sees | Type | Runbook |
|---|---|---|---|---|
| 1 | `bad_api_key_handling` | "Something went wrong" on every message | System defect (config) | [01](runbooks/01-provider-auth-errors.md) |
| 2 | `no_timeout` | Chat spins forever when the provider is slow | System defect | [02](runbooks/02-slow-provider-timeouts.md) |
| 3 | `prompt_regression` | Bot quotes a 30-day refund policy (it's 14) | Model edge case / prompt | [03](runbooks/03-hallucinated-policy-answers.md) |
| 4 | `slow_logs_query` | Support tool is slow to load a user's history | System defect (database) | [04](runbooks/04-slow-support-log-search.md) |
| 5 | `frontend_field_mismatch` | Send button does nothing on the web page | Frontend defect / UX friction | [05](runbooks/05-chat-page-sends-wrong-field.md) |

Each runbook covers what users report, how to reproduce it, where to look (logs, DevTools network tab, SQL, query plans), the root cause, the fix, and when to escalate.

## Run it

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

**Chat app**, offline with no API key needed:

```bash
python -m app.server                     # fixed version
BUGS=all python -m app.server            # every bug on
BUGS=frontend_field_mismatch python -m app.server
```

Then open http://localhost:5000. To use a real model, set `OPENAI_API_KEY` (and optionally `OPENAI_MODEL`).

The offline model can also act up on purpose: `SIM_FAIL=auth` behaves like a revoked API key, and `SIM_LATENCY=12` behaves like a slow provider.

**A bad day vs a normal day**, then triage:

```bash
LLM_TIMEOUT=1 BUGS=all python -m app.demo && LLM_TIMEOUT=1 python -m app.triage
LLM_TIMEOUT=1 python -m app.demo && LLM_TIMEOUT=1 python -m app.triage
```

With every bug on, triage flags all five problems with a category, a suggested action and a runbook link:

```
1. [Model edge case / prompt] answers with facts not in the help article, e.g. 'The Team plan includes 10 seats.'
   affected: 61 requests (51%)
   action:   Check the system prompt still passes the article context; fix via prompt, not code
   runbook:  runbooks/03-hallucinated-policy-answers.md

2. [System defect (frontend) / UX friction] 400 'prompt is required' from the web chat
   ...
3. [System defect] 500s with no error type: the app is swallowing the real error
   ...
```

With the fixes on, the same traffic only shows the provider's own bad moments (a rotated key, a slow patch). Now they're labelled correctly, so they're quick to act on.

## Tests

```bash
pytest -q
```

Each bug has two tests: one reproduces it with the bug on, and one checks the fix with it off. Another test checks that triage catches all five bugs. GitHub Actions runs the tests on every push.

## Project layout

```
app/
  server.py      Flask app: chat API, support view, the planted bugs
  llm.py         OpenAI client or offline simulated provider
  knowledge.py   help-centre articles + retrieval
  telemetry.py   SQLite request log, JSON logs, grounding check
  triage.py      triage report from the telemetry
  demo.py        generates realistic traffic
  static/        chat page (fixed and buggy versions)
runbooks/        one runbook per issue
tests/
```
