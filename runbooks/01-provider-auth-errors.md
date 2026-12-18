# Runbook 01: "Something went wrong" on every message (provider auth errors)

**Type:** system defect (config). Fix by config, then escalate the error handling.

## What users say
"The assistant just says *Something went wrong*." Usually a burst of these at once, from many users.

## Reproduce
```bash
BUGS=bad_api_key_handling SIM_FAIL=auth python -m app.server
curl -s -X POST localhost:5000/api/chat -H 'Content-Type: application/json' -d '{"prompt":"refund?"}'
```

## Where to look
- `python -m app.triage` shows **500s with no error type**. That alone tells you the app is hiding the real error.
- Server log: status 500, `error_type: null`. No provider name, no reason.
- With the fix on, the same failure shows up as `502 provider_auth`, so you know it's the API key straight away.

## Root cause
The chat endpoint wrapped the provider call in a bare `except Exception` and returned a generic 500.
A rotated or revoked API key looked exactly like any other crash.

## Fix
1. Right now: put the correct key in the app's environment and restart. No code change needed.
2. Engineering: catch the provider's auth error on its own, return 502 with a clear message, and log `error_type=provider_auth` (this is what the fixed code path does).
3. Tell the users who hit it that it's fixed. Their request IDs are in the error message.

## Stop it happening again
Alert when `provider_auth` errors go above zero. A bad key fails every request, so one alert catches it in minutes.
