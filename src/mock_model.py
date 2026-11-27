import re

from .config import MANDATORY, ROUTING

RULES = {
    "Access & Identity": ["password reset|forgot.*password", "mfa|authenticator", "account locked|locked out", "new access|grant access"],
    "Network & Connectivity": [r"\bvpn\b", r"wi-fi|wifi|wireless", r"\blan\b|ethernet", r"\bdns\b"],
    "Email & Collaboration": ["outlook|exchange", r"\bteams\b", "shared mailbox", "calendar|meeting invite"],
    "Hardware": ["laptop|battery", "printer|paper jam", "monitor|display", "mouse|keyboard|headset"],
    "Software": ["install", "licen[cs]e|activation", "crash|software error", "update|patch"],
    "Business Application": [r"\bsap\b|\berp\b", r"\bcrm\b", "hr portal", "business app"],
    "Server & Infrastructure": ["server down|filesrv", "storage|volume", "database|db-sql", "backup"],
    "Security": ["phishing", "malware|ransomware", "suspicious activity|unrecognized login"],
}

# More specific service terms take precedence over generic device words.
ORDER = ["Security", "Server & Infrastructure", "Business Application", "Network & Connectivity",
         "Email & Collaboration", "Software", "Access & Identity", "Hardware"]
ERROR = r"\berror\b|denied|timed out|locked|failed|invalid|unavailable"
DEVICE = r"laptop|desktop|phone|workstation|tablet|printer|monitor|keyboard|mouse|asset|headset"
TIME = r"\b(?:since|today|yesterday|ago|at \d|\d{1,2}:\d{2})\b"
USERS = r"\b(?:only i|only me|everyone|all users|team|single user|\d+\s+users)\b"
EVIDENCE = {
    "error_message": ERROR,
    "device": DEVICE,
    "location": r"\b(?:home|office|branch|reception|building|floor|conference room)\b",
    "time_started": TIME,
    "time": TIME,
    "software_name": r"software name|photoshop|acrobat|excel|python|visio|slack|figma",
    "asset_tag_or_model": r"asset|model|printer-fl3-01|thinkpad|dell|logitech",
    "symptom": r"jam|flicker|blank|broken|dead|down|fail|double types|won't|stuck|unavailable",
    "account_or_system": r"\b(?:entra|windows|portal|sso|account|active directory)\b",
    "client_used": r"desktop|browser|mobile|web app",
    "users_affected": USERS,
    "application_name": r"\b(?:erp|crm|sap|hr portal)\b",
    "server_name": r"filesrv-02|db-sql-05|backup-vault|server name|srv-[a-z0-9-]+",
    "what_happened": r"clicked|received|detected|reported|opened|observed|downloaded",
}


def predict(text, taxonomy):
    description, _, subject = text.partition("Subject:")
    subject, _, attachment = subject.partition("Attachment:")
    evidence = f"{description} {attachment}".lower()
    category, subcategory = "Other", "General query"
    for source in (evidence, subject.lower()):
        match = next(
            ((name, taxonomy[name][index]) for name in ORDER
             for index, pattern in enumerate(RULES[name]) if re.search(pattern, source)),
            None,
        )
        if match:
            category, subcategory = match
            evidence = source
            break
    clear_query = bool(re.search(r"opening hours|service desk hours|contact the service desk", evidence))
    impact = "Low"
    if re.search(r"\b(?:[2-9]\d|[1-9]\d{2,})\s+users\b|everyone|all users|critical service down", evidence):
        impact = "High"
    elif re.search(r"\bteam\b|degraded|\b(?:[2-9]|1\d)\s+users\b", evidence):
        impact = "Medium"
    urgency = "Low"
    if re.search(r"block|outage|down|month-end|deadline|urgent|cannot work", evidence):
        urgency = "High"
    elif re.search(r"workaround|intermittent", evidence):
        urgency = "Medium"
    sentiment = "angry" if re.search(r"furious|unacceptable|outraged", evidence) else (
        "frustrated" if "frustrat" in evidence else "calm"
    )
    return dict(
        category=category, subcategory=subcategory, impact=impact, urgency=urgency,
        priority="P4", group=ROUTING[category], ci="", vip=False, sentiment=sentiment,
        confidence=0.45 if category == "Other" and not clear_query else 0.91,
        rationale=dict(category=f"The ticket describes {subcategory.lower()}.", priority="", group=""),
        missing_info=[field for field in MANDATORY[category] if not re.search(EVIDENCE[field], evidence)],
        clarifying_question="", duplicate_of=None, possible_prompt_injection=False,
    )
