# Runbook 05: Chat page does nothing when you press Send

**Type:** system defect (frontend) that looks like UX friction. Escalate to frontend with the network capture.

## What users say
"I type a question, hit Send, and nothing happens." No error on screen. API users and the mobile app are fine.

## Reproduce
```bash
BUGS=frontend_field_mismatch python -m app.server
```
Open http://localhost:5000, send a message, and open DevTools > Network.

## Where to look
- DevTools > Network > `/api/chat`: status **400**, response `{"error": "prompt is required"}`.
- Request payload: `{"message": "...", "user_id": "web-user"}`. The API expects `prompt`.
- Triage: **400 'prompt is required' from the web chat**. Only web traffic hits it, which is why API users never noticed.

## Root cause
A frontend change renamed the payload field from `prompt` to `message`. On top of that, the page drops any non-200 response silently, so the user sees nothing at all.

## Fix
Send `prompt` again, and show error messages with the request ID instead of dropping them. Ideally, add a contract test so the page and the API can't drift apart again.

## Tell the user
"Thanks for flagging this. A bug on our web chat page was stopping messages from sending. It's fixed now, so please try again."
