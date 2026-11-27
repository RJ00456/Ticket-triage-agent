# Architecture

```mermaid
flowchart LR
    T[Untrusted ticket] --> U[Local Streamlit dispatcher or Foundry Responses host]
    U --> G[Trust boundary: validation, redaction and injection checks]
    G --> A[Single agent]
    A <--> L[Local OpenAI or keyword mock]
    A <--> R[Requester lookup and duplicate search]
    A --> P[Post-processing rules]
    P --> D{Dispatcher decision}
    D -->|Approve| W[Mock update_ticket]
    D -->|Reject| X[Audit rejection]
    P --> J[(JSONL audit log)]
    W --> J
    X --> J
```

The guardrails redact known credential and email patterns, clean and bound ticket content and flag common embedded directives. The agent submits the ticket as untrusted data with reference tables and two read-only tools. Pydantic validates the response and the application enforces routing, severity-to-priority mapping, lookup-derived VIP status, allowed missing fields, and duplicate thresholds. The dispatcher can edit the proposal and approve a simulated write-back. Batch and evaluation run the same triage entry point without dispatcher actions.
