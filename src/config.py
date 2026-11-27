import json
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


def read_json(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8-sig"))


def reference(name):
    return read_json(f"reference/{name}.json")


TAXONOMY = reference("taxonomy")
MATRIX = reference("priority_matrix")
ROUTING = reference("routing")
MANDATORY = reference("mandatory_info")
CIS = reference("ci_list")
USERS = reference("users")


def model_backend():
    if os.getenv("MOCK_LLM", "1") == "1":
        return "mock"
    backend = os.getenv("MODEL_BACKEND", "openai")
    if backend not in {"openai", "azure"}:
        raise ValueError("MODEL_BACKEND must be openai or azure.")
    return backend


def mock_mode():
    return model_backend() == "mock"


def duplicate_threshold():
    value = float(os.getenv("DUP_THRESHOLD", "0.6"))
    if not 0 <= value <= 1:
        raise ValueError("DUP_THRESHOLD must be between 0 and 1")
    return value
