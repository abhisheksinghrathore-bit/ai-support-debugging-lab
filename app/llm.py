"""LLM provider wrapper.

Uses the OpenAI API when OPENAI_API_KEY is set. Otherwise it uses a small simulated
provider so the whole lab runs offline (and in CI). The simulator can be told to fail:
  SIM_FAIL=auth      -> behaves like a revoked / wrong API key (HTTP 401)
  SIM_LATENCY=<sec>  -> behaves like a slow provider
"""
import os
import re
import time


class ProviderAuthError(Exception):
    pass


class ProviderTimeout(Exception):
    pass


def _simulated(system: str, user: str, timeout: float | None) -> tuple[str, str]:
    if os.getenv("SIM_FAIL") == "auth":
        raise ProviderAuthError("401 Unauthorized: invalid API key")
    latency = float(os.getenv("SIM_LATENCY", "0"))
    if latency:
        if timeout is not None and latency > timeout:
            time.sleep(timeout)
            raise ProviderTimeout(f"provider did not answer within {timeout}s")
        time.sleep(latency)
    ctx = re.search(r"<context>\n(.*?)\n</context>", system, re.S)
    context = ctx.group(1).strip() if ctx else ""
    if context and context != "(no matching article)":
        return context.split("\n")[0], "simulated"
    # No context: like a real model, it answers confidently anyway.
    q = user.lower()
    if "refund" in q or "money back" in q:
        return "You can get a full refund within 30 days of purchase, no questions asked.", "simulated"
    if "seat" in q:
        return "The Team plan includes 10 seats.", "simulated"
    return "I'm not sure about that. Please contact support.", "simulated"


def complete(system: str, user: str, timeout: float | None) -> tuple[str, str]:
    """Return (answer, model_name). Raises ProviderAuthError / ProviderTimeout."""
    if not os.getenv("OPENAI_API_KEY"):
        return _simulated(system, user, timeout)
    from openai import APITimeoutError, AuthenticationError, OpenAI
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    client = OpenAI(timeout=timeout, max_retries=0)
    try:
        r = client.chat.completions.create(model=model, temperature=0, messages=[
            {"role": "system", "content": system}, {"role": "user", "content": user}])
    except AuthenticationError as e:
        raise ProviderAuthError(str(e)) from e
    except APITimeoutError as e:
        raise ProviderTimeout(str(e)) from e
    return r.choices[0].message.content or "", model
