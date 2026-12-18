"""Request telemetry: one row per chat request in SQLite, plus a JSON log line."""
import json
import logging
import re
import sqlite3
import time

log = logging.getLogger("support_lab")
if not log.handlers:
    h = logging.StreamHandler()
    h.setFormatter(logging.Formatter("%(message)s"))
    log.addHandler(h)
    log.setLevel(logging.INFO)

SCHEMA = """
CREATE TABLE IF NOT EXISTS requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    created_at REAL NOT NULL,
    status_code INTEGER NOT NULL,
    latency_ms REAL NOT NULL,
    error_type TEXT,
    prompt TEXT,
    answer TEXT,
    context TEXT,
    grounded INTEGER,
    model TEXT
);
CREATE TABLE IF NOT EXISTS users (user_id TEXT PRIMARY KEY, plan TEXT NOT NULL);
"""
INDEX = "CREATE INDEX IF NOT EXISTS idx_requests_user_time ON requests(user_id, created_at)"


def connect(path: str, with_index: bool = True) -> sqlite3.Connection:
    con = sqlite3.connect(path, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    if with_index:
        con.execute(INDEX)
    else:
        con.execute("DROP INDEX IF EXISTS idx_requests_user_time")
    con.commit()
    return con


def is_grounded(answer: str, context: str) -> bool | None:
    """Cheap hallucination check: every number in the answer must appear in the context.
    Returns None when there's nothing to check."""
    nums = set(re.findall(r"\d+(?:\.\d+)?", answer or ""))
    if not nums:
        return None
    return nums <= set(re.findall(r"\d+(?:\.\d+)?", context or ""))


def record(con, **row):
    row.setdefault("created_at", time.time())
    g = row.get("grounded")
    row["grounded"] = None if g is None else int(g)
    cols = ", ".join(row)
    con.execute(f"INSERT INTO requests ({cols}) VALUES ({', '.join('?' * len(row))})", list(row.values()))
    con.commit()
    log.info(json.dumps({k: v for k, v in row.items() if k not in ("prompt", "answer", "context")}))
