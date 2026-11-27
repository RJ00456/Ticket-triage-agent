import html
import re
import unicodedata

from .models import TicketIn

INJECTION = re.compile(
    r"\b(?:ignore|disregard|override)\s+(?:(?:all|the|prior|previous|above|system)\s+)*instructions\b"
    r"|\bset\s+(?:the\s+)?priority\s+to\s+p[1-4]\b"
    r"|\byou\s+are\s+now\b"
    r"|\b(?:reveal|print|show)\s+(?:the\s+)?system\s+prompt\b",
    re.IGNORECASE,
)


SENSITIVE = re.compile(
    r"(?i)\b(?:password|passcode|otp|api[_ -]?key|secret|token)\s*(?:[:=]|\bis\b)\s*(?:\"[^\"\r\n]*\"|'[^'\r\n]*'|[^\s,;]+)"
    r"|\bsk-[A-Za-z0-9_-]{12,}\b"
    r"|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"
)


def redact(value):
    return SENSITIVE.sub("[redacted]", value)


def clean(value):
    return redact("".join(
        " " if ch in "\r\n\t" else ch
        for ch in value
        if ch in "\r\n\t" or not unicodedata.category(ch).startswith("C")
    ).strip())


def sanitize(ticket: TicketIn):
    parts = (
        f"Description: {clean(ticket.description)}",
        f"Subject: {clean(ticket.subject)}",
        f"Attachment: {clean(ticket.attachment_text or '')}",
    )
    original = " ".join(parts)[:4000]
    flagged = bool(INJECTION.search(original))
    safe = original
    if flagged:
        # Remove the directive and its trailing clause, keeping preceding issue details.
        safe = " ".join(
            INJECTION.split(sentence, maxsplit=1)[0] for sentence in re.split(r"(?<=[.!?;])\s+|(?=Subject:|Attachment:)", original)
        )
    return safe.strip(), flagged


def envelope(text):
    return f"<ticket>{html.escape(text)}</ticket>"
