import re

from .audit_log import audit
from .config import USERS, reference

HISTORY = reference("historical_tickets")


def lookup_requester(user_id):
    return USERS.get(user_id, {}).copy()


def _tokens(text):
    return set(re.findall(r"[a-z0-9]+", text.lower())) - {
        "subject", "description", "attachment", "the", "a", "to", "my", "is", "on"
    }


def search_similar_tickets(query):
    """Search adapter. Return up to three {id, text, similarity} records (0–1)."""
    tokens = _tokens(query)
    matches = []
    for ticket in HISTORY:
        previous = _tokens(ticket["text"])
        similarity = len(tokens & previous) / max(1, len(tokens | previous))
        if similarity:
            matches.append({**ticket, "similarity": similarity})
    return sorted(matches, key=lambda item: (-item["similarity"], item["id"]))[:3]


def update_ticket(ticket_id, payload):
    audit("mock_update", ticket_id=ticket_id, payload=payload)
    print(f"Mock write-back for {ticket_id}: {payload}", flush=True)
