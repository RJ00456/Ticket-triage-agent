import json
import logging
import os
import re
from time import perf_counter

from openai import AzureOpenAI, OpenAI, OpenAIError
from pydantic import ValidationError

from .audit_log import audit
from .config import CIS, MANDATORY, MATRIX, ROOT, ROUTING, TAXONOMY, duplicate_threshold, model_backend, read_json
from .guardrails import clean, envelope, sanitize
from .mock_model import predict
from .models import TicketIn, TriageResult
from .tools import lookup_requester, search_similar_tickets

LOGGER = logging.getLogger(__name__)
SYSTEM = (ROOT / "prompt/system_prompt.txt").read_text(encoding="utf-8-sig")
REFERENCE = dict(taxonomy=TAXONOMY, priority_matrix=MATRIX, routing=ROUTING, mandatory_info=MANDATORY, ci_list=CIS)
TOOL_NAMES = {
    "lookup_requester": ("user_id", "Look up the current ticket requester's record."),
    "search_similar_tickets": ("query", "Search resolved tickets for a possible duplicate."),
}
TOOLS = [
    {"type": "function", "function": {
        "name": name, "description": description, "strict": True,
        "parameters": {"type": "object", "additionalProperties": False,
                       "properties": {key: {"type": "string"}}, "required": [key]},
    }} for name, (key, description) in TOOL_NAMES.items()
]
AZURE_SCHEMA = read_json("schema/triage_result.json")
AZURE_SCHEMA["properties"]["confidence"].pop("minimum")
AZURE_SCHEMA["properties"]["confidence"].pop("maximum")
QUESTIONS = {
    "error_message": "Could you share the error message or code displayed?",
    "device": "Could you tell us which device was affected?",
    "location": "Could you tell us where you were when the issue occurred?",
    "time_started": "Could you tell us when the issue started?",
    "time": "Could you tell us when this happened?",
    "software_name": "Could you share the name of the affected software?",
    "asset_tag_or_model": "Could you share the affected device's asset tag or model?",
    "symptom": "Could you describe what the affected equipment is doing?",
    "account_or_system": "Could you name the system you were trying to access?",
    "client_used": "Could you tell us which client you were using?",
    "users_affected": "Could you tell us how many people are affected?",
    "application_name": "Could you name the affected application?",
    "server_name": "Could you share the affected server's name?",
    "what_happened": "Could you describe what happened?",
}
GENERAL_QUESTION = "Could you describe what you were trying to do when the issue occurred?"


def azure_response(client, deployment, ticket, text, flagged, requester, matches):
    messages = [
        {"role": "system", "content": SYSTEM + "\nReference data: " + json.dumps(REFERENCE)},
        {"role": "user", "content": json.dumps({
            "untrusted_ticket": envelope(text), "requester_id": clean(ticket.requester_id)[:100],
            "channel": ticket.channel, "possible_prompt_injection": flagged,
        })},
    ]
    tool_results = {"lookup_requester": requester, "search_similar_tickets": matches}
    for round_number in range(5):
        tool_options = {"tools": TOOLS, "parallel_tool_calls": False} if round_number < 4 else {}
        reply = client.chat.completions.create(
            model=deployment, messages=messages, temperature=0, max_completion_tokens=700, store=False,
            response_format={"type": "json_schema", "json_schema": {
                "name": "triage_result", "strict": True, "schema": AZURE_SCHEMA,
            }}, **tool_options,
        ).choices[0].message
        if not reply.tool_calls:
            return reply.content or ""
        if round_number == 4:
            break
        messages.append({"role": "assistant", "tool_calls": [
            call.model_dump(include={"id", "type", "function"}) for call in reply.tool_calls
        ]})
        for call in reply.tool_calls:
            name = call.function.name
            arguments = json.loads(call.function.arguments)
            # Both tools are bound to the original ticket, even if the model rewrites arguments.
            result = {"error": "Unknown or invalid tool call"}
            if name in TOOL_NAMES and isinstance(arguments, dict):
                key, _ = TOOL_NAMES[name]
                if set(arguments) == {key} and isinstance(arguments[key], str):
                    result = tool_results[name]
            messages.append({"role": "tool", "tool_call_id": call.id, "content": json.dumps(result)})
    return ""


def fallback():
    return TriageResult(
        category="Other", subcategory="General query", impact="Low", urgency="Low",
        priority="P4", group=ROUTING["Other"], ci="", vip=False, sentiment="calm",
        confidence=0, rationale={"category": "The issue needs dispatcher review.", "priority": "",
                                 "group": ""}, missing_info=[], clarifying_question=GENERAL_QUESTION,
        duplicate_of=None, possible_prompt_injection=False,
    )


def triage(ticket: TicketIn) -> TriageResult:
    start = perf_counter()
    text, flagged = sanitize(ticket)
    requester = lookup_requester(clean(ticket.requester_id)[:100])
    matches = search_similar_tickets(text)
    duplicate = matches[0]["id"] if matches and matches[0]["similarity"] >= duplicate_threshold() else None
    backend = model_backend()
    use_mock = backend == "mock"
    deployment = "rule-based-mock"
    client = None
    if backend == "openai":
        key = os.getenv("OPENAI_API_KEY")
        if not key:
            raise ValueError("Set OPENAI_API_KEY in the local .env, or enable mock mode.")
        deployment = os.getenv("OPENAI_MODEL") or "gpt-4.1-mini"
        client = OpenAI(api_key=key, timeout=8, max_retries=0)
    elif backend == "azure":
        deployment = os.getenv("AZURE_OPENAI_DEPLOYMENT", "")
        endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
        key = os.getenv("AZURE_OPENAI_API_KEY")
        if not all((endpoint, key, deployment)):
            raise ValueError("Configure the Azure OpenAI endpoint, API key and deployment in .env.")
        client = AzureOpenAI(azure_endpoint=endpoint, api_key=key,
                             api_version=os.getenv("AZURE_OPENAI_API_VERSION") or "2024-10-21",
                             timeout=8, max_retries=0)
    status = "fallback"
    errors = []
    for _ in range(2):
        try:
            raw = json.dumps(predict(text, TAXONOMY)) if use_mock else azure_response(
                client, deployment, ticket, text, flagged, requester, matches
            )
            draft = TriageResult.model_validate_json(raw)
            status = "ok"
            break
        except (ValidationError, ValueError, OpenAIError, IndexError) as exc:
            errors.append(type(exc).__name__)
            LOGGER.warning("Model attempt failed (%s).", type(exc).__name__)
    else:
        draft = fallback()
    category = draft.category
    subcategories = TAXONOMY[category]
    valid_subcategory = draft.subcategory in subcategories
    confidence = draft.confidence if valid_subcategory else max(0.0, draft.confidence - 0.2)
    missing = [field for field in MANDATORY[category] if field in draft.missing_info]
    question = QUESTIONS[missing[0]] if missing else (GENERAL_QUESTION if confidence < 0.7 else "")
    priority = MATRIX[draft.impact][draft.urgency]
    group = ROUTING[category]
    ci = next((name for name in CIS if re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", text, re.I)), "")
    subcategory = draft.subcategory if valid_subcategory else subcategories[0]
    # Generate rationale from bounded labels so raw model text cannot leak ticket content.
    result = TriageResult.model_validate({
        **draft.model_dump(), "subcategory": subcategory, "confidence": confidence,
        "priority": priority, "group": group, "ci": ci, "vip": requester.get("vip", False),
        "missing_info": missing, "clarifying_question": question, "duplicate_of": duplicate,
        "possible_prompt_injection": flagged or draft.possible_prompt_injection,
        "rationale": {
            "category": ("The issue needs dispatcher review." if status == "fallback"
                         else f"The reported issue fits {subcategory} under {category}."),
            "priority": f"{draft.impact} impact and {draft.urgency} urgency map to {priority}.",
            "group": f"The routing policy assigns {category} to {group}.",
        },
    })
    audit_input = {name: clean(value)[:4000] if isinstance(value, str) else value
                   for name, value in ticket.model_dump().items()}
    audit("triage", input=audit_input, output=result.model_dump(), model=deployment, backend=backend,
          evidence={"requester_id": audit_input["requester_id"] if requester else None,
                    "duplicate_similarity": matches[0]["similarity"] if duplicate else None,
                    "matrix_cell": [result.impact, result.urgency], "routing_key": category},
          latency_ms=round((perf_counter() - start) * 1000, 3), status=status, errors=errors)
    return result


def validate_dispatcher_json(value):
    result = TriageResult.model_validate_json(value)
    if result.subcategory not in TAXONOMY[result.category]:
        raise ValueError("Choose a subcategory that belongs to the selected category.")
    if set(result.missing_info) - set(MANDATORY[result.category]):
        raise ValueError("Missing fields must belong to the selected category.")
    if result.priority != MATRIX[result.impact][result.urgency] or result.group != ROUTING[result.category]:
        raise ValueError("Priority and group must match the matrix and routing table.")
    needs_question = result.confidence < 0.7 or bool(result.missing_info)
    question = result.clarifying_question.strip()
    if needs_question and (question.count("?") != 1 or not question.endswith("?")):
        raise ValueError("Provide exactly one clarifying question.")
    if not needs_question and question:
        raise ValueError("Clear the clarifying question when all mandatory information is present.")
    if re.search(r"\b(?:password|passcode|otp|secret)\b", question, re.I):
        raise ValueError("Use a clarifying question that does not mention credentials.")
    return result
