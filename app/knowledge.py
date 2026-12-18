"""Tiny help-centre knowledge base the assistant is supposed to answer from."""
import re

ARTICLES = {
    "refund": "Refunds: paid plans can be refunded within 14 days of purchase. After 14 days we offer account credit instead.",
    "password": "Password reset: use 'Forgot password' on the sign-in page. The reset link expires after 30 minutes.",
    "export": "Data export: go to Settings > Data > Export. Exports are emailed as a CSV within 10 minutes.",
    "seats": "Seats: the Team plan includes 5 seats. Extra seats cost $8 per seat per month.",
}


def retrieve(question: str) -> str:
    q = question.lower()
    hits = [text for key, text in ARTICLES.items() if key in q or key.rstrip("s") in q]
    if not hits and re.search(r"money back|cancel", q):
        hits = [ARTICLES["refund"]]
    return "\n".join(hits)
