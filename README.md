# Ticket Triage and Routing Agent

A Python 3.11+ demo that proposes the category, priority, assignment group, configuration item, and follow-up for one IT service desk ticket. The Streamlit console lets a dispatcher edit the strict JSON proposal, approve a simulated write-back, or reject it. See [the architecture diagram](docs/architecture.md).

## Run locally

From this directory, on PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
$env:MOCK_LLM = "1"
python -m pytest
python evaluate.py
streamlit run app.py
```

On macOS or Linux, activate with `source .venv/bin/activate`, copy with `cp .env.example .env`, and use `export MOCK_LLM=1`. Mock mode is the default. For a quick demo, enter “VPN error 809 blocks work on laptop from home since 09:00” with requester u001. After triage, enter a dispatcher ID and click **Approve and write back**. The mock prints and logs the payload. **Reject** records a rejection. The Batch tab takes CSV headers `subject,description,channel,requester`; use IDs u001 through u010. `attachment_text` is optional. The Evaluation tab reads the files written by `evaluate.py`.

## Run locally with the organizer OpenAI key

Copy the example to a local `.env`. Set `MOCK_LLM=0`, `MODEL_BACKEND=openai`, and `OPENAI_API_KEY` to the assigned key. The default `OPENAI_MODEL` is `gpt-4.1-mini`. Remove any shell override with `Remove-Item Env:MOCK_LLM -ErrorAction SilentlyContinue`. Start the local UI with `streamlit run app.py --server.address 127.0.0.1`. Use the organizer key only for local development and testing. Keep the hosted demo in mock mode.

### Run the local Microsoft Foundry template adapter

Use Python 3.13 for this path. The adapter uses the Foundry Responses host and a single workflow executor that delegates to the same validated triage function as the dispatcher. You can test it in mock or local OpenAI mode. No Azure resources are required.

```powershell
python -m pip install -r requirements-foundry.txt
python -m pip check
python main.py
```

From a second PowerShell window, send a synthetic ticket to port 8088:

```powershell
$ticket = @{subject='VPN'; description='VPN error 809 blocks work on laptop from home since 09:00'; channel='portal'; requester_id='u001'} | ConvertTo-Json -Compress
$body = @{input=$ticket; store=$false} | ConvertTo-Json -Compress
Invoke-RestMethod -Uri http://127.0.0.1:8088/responses -Method Post -ContentType 'application/json' -Body $body | ConvertTo-Json -Depth 12
```

The `azure.yaml` follows the participant guide's AZD layout. If the organizer requires the AZD workflow, initialize with `azd ai agent init`, preserve the existing YAML, then use `azd ai agent run`. Keep Azure provisioning and deployment outside the local track.

## Judge submission

See the [demo script](docs/demo.md), [Parts A–C draft](docs/submission.md), and [safety test results](docs/safety-tests.md). The repository includes synthetic test data and saved mock evidence.

## Use an Azure AI Foundry deployment

Copy the example to `.env`, set `MOCK_LLM=0`, and fill in `AZURE_OPENAI_ENDPOINT` (the resource base URL), `AZURE_OPENAI_API_KEY`, and `AZURE_OPENAI_DEPLOYMENT` (the deployment name). The version defaults to `2024-10-21`. Use a deployment that supports Chat Completions, temperature 0, function calls, and structured outputs, such as a compatible GPT-4o deployment. Remove the shell's mock override with `Remove-Item Env:MOCK_LLM -ErrorAction SilentlyContinue` on PowerShell or `unset MOCK_LLM` on POSIX. Run `python evaluate.py` or restart Streamlit. Live Azure behavior depends on the configured deployment.

The API receives a strict JSON schema with two read-only function tools and parallel tool calling disabled. The local schema and Pydantic enforce the confidence bounds because Azure's documented structured-output subset omits numeric bounds. See [Microsoft's structured output documentation](https://learn.microsoft.com/en-us/azure/foundry/openai/how-to/structured-outputs).

## Replace duplicate search with Azure AI Search

Index the resolved records with an `id` key and a searchable `text` field. Replace the body of `src.tools.search_similar_tickets` with a SearchClient query that retrieves candidates. Rerank those candidates with the existing token-overlap calculation, or normalize and calibrate your replacement score on labeled tickets. Return up to three records ordered by descending similarity, each with `id`, `text`, and `similarity` in the 0–1 range. The default cutoff is `DUP_THRESHOLD=0.6`. Keep search credentials in the environment and use read-only access.

## Demo choices

- The data includes 10 fictitious users, 50 resolved tickets, and 35 evaluation tickets. Evaluation tags overlap. Expected duplicate tickets also count toward clear cases.
- The mock uses keyword and phrase matching. It favors description and attachment evidence over the subject. Duplicate matching uses Jaccard token similarity. Local rules choose a single fixed, credential-free question in the order of the category's mandatory fields.
- `eval_results.json` contains per-ticket outcomes and `eval_report.md` contains the summary. The evaluator gates on valid proposals and correct routing, classification, and priority with the injection flag set for the two injection cases. Mock metrics measure this synthetic fixture.
- Ticket content and retrieved text are untrusted. The app strips controls, bounds the combined text, escapes delimiters, and filters sentences with recognized directives. The regex is a heuristic with limited coverage. Tool queries are bound to the current ticket and requester, and text shown in agent rationales comes from controlled labels.
- The console uses a local, self-reported dispatcher ID. Only the explicit per-ticket approval button calls the mock writer. The demo sends no real service desk updates. It appends triage inputs, proposals, timestamps, model labels, latency, and dispatcher actions to `logs/audit.jsonl`. Use synthetic inputs only, since the log retains sanitized ticket text with pattern-based redaction. Never enter credentials into a ticket.
