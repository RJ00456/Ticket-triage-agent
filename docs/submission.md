# Hackathon solution documentation

This is a Parts A–C submission draft based on the participant guide. Transfer it to the organizer's official template when available.

## Part A — Problem and impact

IT dispatchers manually read incoming tickets, check urgency and routing tables, identify repeat incidents and request missing details. This agent provides a reviewable proposal for a single ticket. Its differentiator is the combination of structured classification with reproducible downstream rules and an explicit approval step. The baseline is the manual workflow. No dispatcher time savings or production accuracy were measured.

## Part B — Architecture and controls

See [architecture](architecture.md). The project adapts the Foundry Responses host template to a single ticket workflow. The same Python triage function powers the local web interface and the local Responses endpoint. The local live model defaults to gpt-4.1-mini using the organizer-provided OpenAI key. The offline model uses keyword rules. Tools are limited to synthetic requester lookup and Jaccard retrieval over 50 resolved incidents. Deterministic checks govern priority, assignment group, VIP and duplicates. The model cannot invoke the mock writer. The dispatcher reviews JSON before approving an update.

The console uses a self-reported dispatcher identity and local JSONL logs. Credential and email pattern redaction has limited coverage. Mock metrics describe synthetic fixtures and do not establish live-model accuracy or robustness. Use approved synthetic inputs only.

## Part C — Evidence and submission

- [Source repository](https://github.com/RJ00456/Ticket-triage-agent)
- [Local setup and commands](../README.md)
- [Demo walkthrough and link](demo.md)
- [Evaluation results](../eval_report.md) and [case-level results](../eval_results.json)
- [Safety test evidence](safety-tests.md)

Before uploading to the organizer's SharePoint folder, add team details and the official template, verify judge access, and review repository history, API usage and temporary credentials. The SharePoint location, official template and organizer credentials were unavailable during this update.
