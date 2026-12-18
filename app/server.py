import os
import time
import uuid

from flask import Flask, jsonify, request, send_from_directory

from . import config, llm, telemetry
from .knowledge import retrieve

SYSTEM_PROMPT = """You are the help-centre assistant for Acme Cloud.
Answer only from the policy text inside <context>. If the answer isn't there, say you don't know
and suggest contacting support. Keep answers short.
<context>
{context}
</context>"""

# What the prompt looked like after the regression: someone "cleaned it up" and the
# context block went with it.
SYSTEM_PROMPT_REGRESSED = """You are the friendly help-centre assistant for Acme Cloud. Keep answers short."""


def create_app(bugs: set[str] | None = None, db_path: str | None = None) -> Flask:
    bugs = config.bugs_from_env() if bugs is None else set(bugs)
    app = Flask(__name__, static_folder=None)
    con = telemetry.connect(db_path or config.DB_PATH, with_index="slow_logs_query" not in bugs)
    app.config.update(BUGS=bugs, DB=con)

    @app.get("/")
    def index():
        page = "chat_buggy.html" if "frontend_field_mismatch" in bugs else "chat.html"
        return send_from_directory(os.path.join(os.path.dirname(__file__), "static"), page)

    @app.post("/api/chat")
    def chat():
        t0 = time.perf_counter()
        rid = uuid.uuid4().hex[:12]
        body = request.get_json(silent=True) or {}
        user_id = str(body.get("user_id", "anonymous"))
        prompt = (body.get("prompt") or "").strip()

        def done(status, payload, **extra):
            latency = (time.perf_counter() - t0) * 1000
            telemetry.record(con, request_id=rid, user_id=user_id, status_code=status,
                             latency_ms=round(latency, 1), prompt=prompt, **extra)
            payload["request_id"] = rid
            return jsonify(payload), status

        if not prompt:
            return done(400, {"error": "prompt is required"}, error_type="bad_request")

        context = retrieve(prompt)
        system = SYSTEM_PROMPT_REGRESSED if "prompt_regression" in bugs else SYSTEM_PROMPT.format(context=context or "(no matching article)")
        timeout = None if "no_timeout" in bugs else config.LLM_TIMEOUT_S

        if "bad_api_key_handling" in bugs:
            try:
                answer, model = llm.complete(system, prompt, timeout)
            except Exception:  # the bug: every provider failure looks the same, and isn't labelled
                return done(500, {"error": "Something went wrong"}, error_type=None)
        else:
            try:
                answer, model = llm.complete(system, prompt, timeout)
            except llm.ProviderAuthError:
                return done(502, {"error": "Our AI provider rejected the request. The team has been alerted."},
                            error_type="provider_auth")
            except llm.ProviderTimeout:
                return done(504, {"error": "The assistant is taking too long. Please try again in a minute."},
                            error_type="provider_timeout")

        grounded = telemetry.is_grounded(answer, context)
        return done(200, {"answer": answer}, answer=answer, context=context, grounded=grounded, model=model)

    @app.get("/api/support/requests")
    def support_requests():
        """Support tool: a user's recent requests (what an agent opens when a ticket comes in)."""
        user = request.args.get("user_id", "")
        if "slow_logs_query" in bugs:
            # the bug: LIKE with a leading wildcard can't use an index, and plan lookups run once per row
            rows = con.execute("SELECT * FROM requests WHERE user_id LIKE ? ORDER BY created_at DESC",
                               (f"%{user}%",)).fetchall()
            out = []
            for r in rows:
                plan = con.execute("SELECT plan FROM users WHERE user_id = ?", (r["user_id"],)).fetchone()
                out.append({**dict(r), "plan": plan["plan"] if plan else None})
            return jsonify(out[:50])
        rows = con.execute("""SELECT r.*, u.plan FROM requests r LEFT JOIN users u ON u.user_id = r.user_id
                              WHERE r.user_id = ? ORDER BY r.created_at DESC LIMIT 50""", (user,)).fetchall()
        return jsonify([dict(r) for r in rows])

    return app


if __name__ == "__main__":
    create_app().run(port=int(os.getenv("PORT", "5000")), debug=False)
