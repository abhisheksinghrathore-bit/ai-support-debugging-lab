"""Triage report from the request telemetry.

    python -m app.triage                 # last 24 h from support_lab.db
    python -m app.triage --db other.db --hours 2

Groups what users are hitting, says whether it looks like UX friction, a model edge case
or a system defect, what to do about it, and which runbook covers it.
"""
import argparse
import sqlite3
import statistics
import time

from . import config

RUNBOOKS = {
    "unlabelled_500": "runbooks/01-provider-auth-errors.md",
    "provider_auth": "runbooks/01-provider-auth-errors.md",
    "provider_timeout": "runbooks/02-slow-provider-timeouts.md",
    "slow_requests": "runbooks/02-slow-provider-timeouts.md",
    "ungrounded": "runbooks/03-hallucinated-policy-answers.md",
    "slow_support_query": "runbooks/04-slow-support-log-search.md",
    "bad_request": "runbooks/05-chat-page-sends-wrong-field.md",
}


def pct(xs, p):
    if not xs:
        return 0.0
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(p / 100 * (len(xs) - 1))))]


def analyse(con: sqlite3.Connection, hours: float = 24) -> list[dict]:
    con.row_factory = sqlite3.Row
    since = time.time() - hours * 3600
    rows = con.execute("SELECT * FROM requests WHERE created_at >= ?", (since,)).fetchall()
    n = len(rows)
    issues = []
    if not n:
        return issues

    def add(key, count, finding, category, action):
        issues.append({"key": key, "count": count, "share": count / n, "finding": finding,
                       "category": category, "action": action, "runbook": RUNBOOKS[key]})

    unlabelled = [r for r in rows if r["status_code"] >= 500 and not r["error_type"]]
    if unlabelled:
        add("unlabelled_500", len(unlabelled), "500s with no error type: the app is swallowing the real error",
            "System defect", "Escalate to engineering: errors need to be classified before they can be triaged")
    auth = [r for r in rows if r["error_type"] == "provider_auth"]
    if auth:
        add("provider_auth", len(auth), "AI provider rejecting our API key",
            "System defect (config)", "Rotate / fix the provider key, no code change needed; tell affected users it's fixed")
    timeouts = [r for r in rows if r["error_type"] == "provider_timeout"]
    ok_lat = [r["latency_ms"] for r in rows if r["status_code"] == 200]
    p95 = pct(ok_lat, 95)
    if timeouts:
        add("provider_timeout", len(timeouts), "provider timeouts returned to users",
            "System defect (upstream)", "Check provider status page; escalate if it lasts > 15 min")
    budget_ms = config.LLM_TIMEOUT_S * 1000
    slow = [r for r in rows if r["status_code"] == 200 and r["latency_ms"] > budget_ms]
    if slow:
        add("slow_requests", len(slow), f"successful requests slower than the {budget_ms:.0f} ms timeout budget "
            f"(slowest {max(r['latency_ms'] for r in slow):.0f} ms): nothing is cutting slow provider calls off",
            "System defect", "Escalate: the provider call likely has no timeout")
    ungrounded = [r for r in rows if r["grounded"] == 0]
    if ungrounded:
        ex = ungrounded[0]
        add("ungrounded", len(ungrounded),
            f"answers with facts not in the help article, e.g. '{(ex['answer'] or '')[:70]}'",
            "Model edge case / prompt", "Check the system prompt still passes the article context; fix via prompt, not code")
    bad = [r for r in rows if r["error_type"] == "bad_request"]
    if bad:
        add("bad_request", len(bad), "400 'prompt is required' from the web chat",
            "System defect (frontend) / UX friction", "Check the request payload in DevTools > Network; escalate to frontend")
    plan = " ".join(r[3] for r in con.execute(
        "EXPLAIN QUERY PLAN SELECT * FROM requests WHERE user_id LIKE '%x%' ORDER BY created_at DESC").fetchall())
    has_index = bool(con.execute("SELECT 1 FROM sqlite_master WHERE type='index' AND name='idx_requests_user_time'").fetchone())
    if not has_index:
        add("slow_support_query", 0, f"support log search can't use an index (plan: {plan})",
            "System defect (database)", "Escalate: add index on requests(user_id, created_at) and use exact match")
    return sorted(issues, key=lambda i: -i["count"])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default="support_lab.db")
    ap.add_argument("--hours", type=float, default=24)
    a = ap.parse_args()
    con = sqlite3.connect(a.db)
    con.row_factory = sqlite3.Row
    total = con.execute("SELECT COUNT(*) FROM requests WHERE created_at >= ?", (time.time() - a.hours * 3600,)).fetchone()[0]
    issues = analyse(con, a.hours)
    print(f"Triage report: {total} requests in the last {a.hours:g} h\n")
    if not issues:
        print("Nothing to triage. Error rate and answers look normal.")
        return
    for i, it in enumerate(issues, 1):
        share = f"{it['count']} requests ({it['share']:.0%})" if it["count"] else "config check"
        print(f"{i}. [{it['category']}] {it['finding']}\n   affected: {share}\n   action:   {it['action']}\n   runbook:  {it['runbook']}\n")


if __name__ == "__main__":
    main()
