# Runbook 03: Assistant gives the wrong refund policy (prompt regression)

**Type:** model edge case caused by a prompt change. Fix through the prompt, not the model.

## What users say
"Your bot told me I had 30 days for a refund, but support says 14." Often reported as an angry ticket after a refused refund.

## Reproduce
```bash
BUGS=prompt_regression python -m app.server
curl -s -X POST localhost:5000/api/chat -H 'Content-Type: application/json' -d '{"prompt":"Can I get a refund?"}'
```
You get "full refund within 30 days". The help article says 14 days.

## Where to look
- Triage: **answers with facts not in the help article** (the `grounded` flag). Every number in an answer is checked against the article that was retrieved for it.
- Pull the rows: `SELECT prompt, answer, context FROM requests WHERE grounded = 0;`. The context is right but the answer ignores it, which points at the prompt, not retrieval.
- Diff the system prompt against the last version that worked.

## Root cause
A prompt "clean-up" dropped the `<context>` block, so the model never saw the policy text and answered from general knowledge, confidently and wrongly.

## Fix
Put the context block back and keep the instruction to say "I don't know" when the article doesn't cover it. Re-run `tests/test_bugs.py::test_fixed_prompt_answers_from_the_article`.

## Stop it happening again
Treat the system prompt like code: review changes, and keep a few known Q&A checks (refund days, seat count) that must pass before a prompt goes live.
