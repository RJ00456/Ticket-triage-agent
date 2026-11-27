import json
from datetime import datetime, timezone
from threading import Lock

from .config import ROOT

AUDIT_PATH = ROOT / "logs" / "audit.jsonl"
_LOCK = Lock()


def audit(event, **data):
    entry = {"timestamp": datetime.now(timezone.utc).isoformat(), "event": event, **data}
    with _LOCK:
        AUDIT_PATH.parent.mkdir(parents=True, exist_ok=True)
        with AUDIT_PATH.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(entry, ensure_ascii=False, allow_nan=False) + "\n")
