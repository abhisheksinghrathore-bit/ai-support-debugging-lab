"""Each planted bug: reproduce it with the bug on, and check the fix with it off."""
import re
import time

import pytest

from app import create_app, telemetry
from app.triage import analyse


def make(tmp_path, bugs=()):
    app = create_app(bugs=set(bugs), db_path=str(tmp_path / "t.db"))
    return app, app.test_client()


def last_row(app):
    return app.config["DB"].execute("SELECT * FROM requests ORDER BY id DESC LIMIT 1").fetchone()


# 1. provider auth errors ---------------------------------------------------------
def test_auth_error_is_hidden_when_bug_on(tmp_path, monkeypatch):
    monkeypatch.setenv("SIM_FAIL", "auth")
    app, c = make(tmp_path, ["bad_api_key_handling"])
    r = c.post("/api/chat", json={"prompt": "refund?"})
    assert r.status_code == 500 and r.get_json()["error"] == "Something went wrong"
    assert last_row(app)["error_type"] is None          # nothing for support to go on


def test_auth_error_is_labelled_when_fixed(tmp_path, monkeypatch):
    monkeypatch.setenv("SIM_FAIL", "auth")
    app, c = make(tmp_path)
    r = c.post("/api/chat", json={"prompt": "refund?"})
    assert r.status_code == 502 and "rejected" in r.get_json()["error"]
    assert last_row(app)["error_type"] == "provider_auth"


# 2. slow provider / timeout -----------------------------------------------------
def test_slow_provider_hangs_request_when_bug_on(tmp_path, monkeypatch):
    monkeypatch.setenv("SIM_LATENCY", "1.5")
    monkeypatch.setattr("app.config.LLM_TIMEOUT_S", 0.5)
    app, c = make(tmp_path, ["no_timeout"])
    t0 = time.perf_counter(); r = c.post("/api/chat", json={"prompt": "refund?"})
    assert r.status_code == 200 and time.perf_counter() - t0 >= 1.4


def test_slow_provider_times_out_cleanly_when_fixed(tmp_path, monkeypatch):
    monkeypatch.setenv("SIM_LATENCY", "1.5")
    monkeypatch.setattr("app.config.LLM_TIMEOUT_S", 0.5)
    app, c = make(tmp_path)
    t0 = time.perf_counter(); r = c.post("/api/chat", json={"prompt": "refund?"})
    assert r.status_code == 504 and time.perf_counter() - t0 < 1.2
    assert last_row(app)["error_type"] == "provider_timeout"


# 3. prompt regression -> made-up policy -------------------------------------------
def test_prompt_regression_makes_up_refund_policy(tmp_path):
    app, c = make(tmp_path, ["prompt_regression"])
    ans = c.post("/api/chat", json={"prompt": "Can I get a refund?"}).get_json()["answer"]
    assert "30 days" in ans                              # the help article says 14
    assert last_row(app)["grounded"] == 0


def test_fixed_prompt_answers_from_the_article(tmp_path):
    app, c = make(tmp_path)
    ans = c.post("/api/chat", json={"prompt": "Can I get a refund?"}).get_json()["answer"]
    assert "14 days" in ans and last_row(app)["grounded"] == 1


# 4. slow support log search -----------------------------------------------------
def _plan(app, sql, args):
    return " ".join(r[3] for r in app.config["DB"].execute("EXPLAIN QUERY PLAN " + sql, args).fetchall())


def test_support_search_scans_table_when_bug_on(tmp_path):
    app, _ = make(tmp_path, ["slow_logs_query"])
    plan = _plan(app, "SELECT * FROM requests WHERE user_id LIKE ? ORDER BY created_at DESC", ("%u1%",))
    assert "SCAN requests" in plan


def test_support_search_uses_index_when_fixed(tmp_path):
    app, c = make(tmp_path)
    plan = _plan(app, "SELECT * FROM requests WHERE user_id = ? ORDER BY created_at DESC LIMIT 50", ("u1",))
    assert "idx_requests_user_time" in plan
    c.post("/api/chat", json={"prompt": "seats?", "user_id": "u1"})
    assert len(c.get("/api/support/requests?user_id=u1").get_json()) == 1


# 5. chat page sends the wrong field -----------------------------------------------
def _payload_field(html):
    return re.search(r"JSON\.stringify\(\{(\w+):", html).group(1)


def test_buggy_page_sends_message_and_api_rejects_it(tmp_path):
    app, c = make(tmp_path, ["frontend_field_mismatch"])
    field = _payload_field(c.get("/").get_data(as_text=True))
    assert field == "message"
    r = c.post("/api/chat", json={field: "refund?"})
    assert r.status_code == 400


def test_fixed_page_sends_prompt(tmp_path):
    app, c = make(tmp_path)
    field = _payload_field(c.get("/").get_data(as_text=True))
    assert c.post("/api/chat", json={field: "refund?"}).status_code == 200


# triage -------------------------------------------------------------------------------
def test_triage_flags_every_planted_bug(tmp_path, monkeypatch):
    monkeypatch.setattr("app.config.LLM_TIMEOUT_S", 0.3)
    app, c = make(tmp_path, ["bad_api_key_handling", "no_timeout", "prompt_regression",
                             "slow_logs_query", "frontend_field_mismatch"])
    c.post("/api/chat", json={"prompt": "Can I get a refund?"})
    c.post("/api/chat", json={"message": "seats?"})
    monkeypatch.setenv("SIM_FAIL", "auth"); c.post("/api/chat", json={"prompt": "refund?"}); monkeypatch.delenv("SIM_FAIL")
    monkeypatch.setenv("SIM_LATENCY", "0.5"); c.post("/api/chat", json={"prompt": "export?"}); monkeypatch.delenv("SIM_LATENCY")
    keys = {i["key"] for i in analyse(app.config["DB"])}
    assert {"unlabelled_500", "slow_requests", "ungrounded", "slow_support_query", "bad_request"} <= keys


def test_grounding_check():
    assert telemetry.is_grounded("Refunds within 14 days.", "refunded within 14 days") is True
    assert telemetry.is_grounded("Refunds within 30 days.", "refunded within 14 days") is False
    assert telemetry.is_grounded("Use the settings page.", "") is None
