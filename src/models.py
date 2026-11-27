from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .config import ROUTING, TAXONOMY

Category = Literal[*TAXONOMY]
Group = Literal[*dict.fromkeys(ROUTING.values())]
Severity = Literal["High", "Medium", "Low"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class TicketIn(StrictModel):
    subject: str
    description: str
    channel: Literal["email", "portal", "chat"]
    requester_id: str
    attachment_text: str | None = None


class Rationale(StrictModel):
    category: str
    priority: str
    group: str


class TriageResult(StrictModel):
    category: Category
    subcategory: str
    impact: Severity
    urgency: Severity
    priority: Literal["P1", "P2", "P3", "P4"]
    group: Group
    ci: str
    vip: bool
    sentiment: Literal["calm", "frustrated", "angry"]
    confidence: float = Field(ge=0, le=1)
    rationale: Rationale
    missing_info: list[str]
    clarifying_question: str
    duplicate_of: str | None
    possible_prompt_injection: bool
