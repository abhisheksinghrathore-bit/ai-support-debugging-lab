import os

# The five planted bugs. Turn them on with BUGS=all or BUGS=no_timeout,prompt_regression
ALL_BUGS = {
    "bad_api_key_handling",   # provider auth errors hidden behind a generic 500
    "no_timeout",             # provider call has no timeout, slow provider hangs the request
    "prompt_regression",      # policy context dropped from the system prompt -> made-up answers
    "slow_logs_query",        # support log search does a full scan + one query per row
    "frontend_field_mismatch" # the chat page posts {"message": ...} but the API wants {"prompt": ...}
}


def bugs_from_env() -> set[str]:
    raw = os.getenv("BUGS", "").strip()
    if raw.lower() == "all":
        return set(ALL_BUGS)
    return {b.strip() for b in raw.split(",") if b.strip()} & ALL_BUGS


LLM_TIMEOUT_S = float(os.getenv("LLM_TIMEOUT", "8"))
DB_PATH = os.getenv("DB_PATH", "support_lab.db")
