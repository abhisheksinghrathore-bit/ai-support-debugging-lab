# Runbook 04: Support tool takes ages to load a user's history

**Type:** system defect (database). Escalate to engineering with the query plan.

## What support agents say
"Opening a customer's chat history takes forever, and it's getting worse every week."

## Reproduce
```bash
BUGS=slow_logs_query python -m app.demo      # fills the DB
sqlite3 support_lab.db "EXPLAIN QUERY PLAN SELECT * FROM requests WHERE user_id LIKE '%user-001%' ORDER BY created_at DESC;"
```
The plan says `SCAN requests` plus a temp B-tree for the sort: it reads the whole table every time.

## Where to look
- Triage: **support log search can't use an index**, with the query plan.
- The endpoint also runs one extra `SELECT plan FROM users` per row (N+1), so a user with 50 requests costs 51 queries.

## Root cause
1. No index on `requests(user_id, created_at)`.
2. `LIKE '%...%'` with a leading wildcard can't use an index anyway.
3. Plan lookups ran once per row instead of a single join.

## Fix
Add the index, match `user_id` exactly, join `users` once, and cap the result at 50 rows. The plan then shows `SEARCH requests USING INDEX idx_requests_user_time`.
