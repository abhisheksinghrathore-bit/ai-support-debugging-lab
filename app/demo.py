"""Generate realistic traffic so there's something to triage.

    BUGS=all python -m app.demo      # a bad day: every planted bug live
    python -m app.demo               # the same traffic with the fixes
"""
import os
import random

from . import config
from .server import create_app

QUESTIONS = ["Can I get a refund?", "How do I get my money back if I cancel?", "How many seats on the Team plan?",
             "How do I export my data?", "I forgot my password", "How long does a refund take?",
             "What does an extra seat cost?", "Where do I find data export?"]


def main():
    db = os.getenv("DB_PATH", config.DB_PATH)
    if os.path.exists(db):
        os.remove(db)
    bugs = config.bugs_from_env()
    app = create_app(bugs=bugs, db_path=db)
    con = app.config["DB"]
    rnd = random.Random(7)
    for u in range(40):
        con.execute("INSERT OR IGNORE INTO users VALUES (?, ?)", (f"user-{u:03d}", rnd.choice(["free", "team", "business"])))
    con.commit()
    c = app.test_client()
    for i in range(120):
        user = f"user-{rnd.randrange(40):03d}"
        q = rnd.choice(QUESTIONS)
        env = {}
        if i % 15 == 0:
            env["SIM_FAIL"] = "auth"          # key rotated without updating the app
        elif i % 20 == 3:
            env["SIM_LATENCY"] = "1.2"         # provider having a slow patch
        old = {k: os.environ.get(k) for k in env}
        os.environ.update(env)
        try:
            if i % 9 == 4:                     # traffic from the web chat page
                field = "message" if "frontend_field_mismatch" in bugs else "prompt"
                c.post("/api/chat", json={field: q, "user_id": user})
            else:
                c.post("/api/chat", json={"prompt": q, "user_id": user})
        finally:
            for k, v in old.items():
                os.environ.pop(k) if v is None else os.environ.__setitem__(k, v)
    print(f"Wrote 120 requests to {db} with bugs: {sorted(bugs) or 'none'}")


if __name__ == "__main__":
    main()
