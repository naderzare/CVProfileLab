# 06 · Model connections

[Study guides](README.md) · [Connection checks](../scripts/test_connections.py)

## Two catalogues

- [llm_models.json](../configs/llm_models.json) contains the `models` list. Each model defines a provider, an API and the environment variable names for its URL, deployment and key.
- [llm_configurations.json](../configs/llm_configurations.json) contains the `configurations` list. Each entry references a `model_id` and defines its output format, token budget, reasoning settings and optional prices.

Select configuration IDs in a study plan, for example `"llm_configurations": ["qwen4-low", "qwen4-high"]`. Both IDs use the same `qwen-local` model. Each uses a different requested reasoning effort. Keep credentials and actual endpoint values in your private `.env`.

**Migrating existing deployments.** The loader reads only the two linked JSON files. It ignores previous local override files. Keep the old files for older checkouts. Copy any required nonsecret definitions to the matching catalogue, updating existing entries by ID to avoid duplicates. The former Qwen alias that requested high effort is now `qwen4-high`. Review your historical settings before comparing results.

## Qwen plans

Set `LOCAL_MODEL` and `LOCAL_BASE_URL` using [.env.example](../.env.example). The bundled Qwen configurations assume a local Chat Completions server with structured output and reasoning effort support. Verify the selected model and token budget against your deployment.

Run `python scripts/test_connections.py --check` offline. After verifying the endpoint, use `python scripts/test_connections.py --config qwen4-high` for one potentially billable synthetic probe. Repeat for `qwen4-low` when needed. Check server logs for effective effort. A successful JSON response alone cannot confirm it.

## Optional cost estimates

For each configuration with known pricing, add `prices_per_million_usd` alongside `model_id`. The following illustrative numbers are in USD per million tokens.

```json
{
  "id": "example-priced",
  "model_id": "azure-responses",
  "prices_per_million_usd": {"input": 1, "output": 3, "cached": 0.25, "cache_write": 1.5}
}
```

Supply nonnegative input and output rates. Cached reads and cache writes are optional. The runner leaves cost unknown if the required usage or rates are missing. These local estimates do not enforce a spending cap.

## Why use a thin client

A changed request or an automatically repaired score could alter the observation. The client uses the official OpenAI and Anthropic Python SDKs with automatic retries disabled. Pydantic validates returned scores locally. Each call makes one non-streaming attempt. The client never asks the model to repair its answer, switches providers or tries a different output mode.

The base URL, credentials and deployment can change without editing study files. Different configurations can reference the same deployment. The three Responses examples show how to vary effort. They are independent options. Adding an option does not schedule an experiment.

## Connect one model

Use Python 3.10 or newer. From the repository root, run the following in an activated virtual environment.

```sh
python -m pip install -r requirements-llm.txt
python scripts/test_connections.py --check
```

The offline check validates catalogue structure and references and lists the IDs. It does not read credentials or establish connectivity. Copy [.env.example](../.env.example) to `.env` once. In PowerShell, use `Copy-Item .env.example .env` if the destination does not exist. Fill only the variables for the chosen model. Process environment values take priority. Keep credentials out of JSON, prompts, logs and version control.

| Configuration ID | Base URL variable and example | Additional variables |
| --- | --- | --- |
| `responses-default`, `responses-low`, `responses-high` | `AZURE_OPENAI_BASE_URL` = `https://RESOURCE.openai.azure.com/openai/v1/` | `AZURE_OPENAI_API_KEY`, `AZURE_RESPONSES_DEPLOYMENT` |
| `chat-default` | Same Azure OpenAI v1 base | `AZURE_OPENAI_API_KEY`, `AZURE_CHAT_DEPLOYMENT` |
| `claude-default` | `CLAUDE_BASE_URL` = `https://RESOURCE.services.ai.azure.com/anthropic` | `CLAUDE_API_KEY`, `CLAUDE_DEPLOYMENT` |
| `local-default`, `qwen4-low`, `qwen4-high` | `LOCAL_BASE_URL` = `http://127.0.0.1:8033/v1` | `LOCAL_MODEL` |

Use a deployment name on Azure. The SDK appends the operation path. Do not include query strings, credentials or an operation path in the URL. Remote endpoints require HTTPS and API key authentication. Entra-only deployments are outside this version. The local example accepts keyless Chat Completions on loopback and uses `max_tokens`.

For direct vendor access, add a new model ID, set the actual provider and reference separate environment variable names. Example base URLs are `https://api.openai.com/v1` and `https://api.anthropic.com`. Use the vendor's model identifier. Keep the actual developer and family accurate for analysis. The sample labels do not detect or verify the service behind a deployment.

For one **live**, potentially billable check, choose a single ID.

```sh
python scripts/test_connections.py --config responses-default
```

The probe asks for a fixed score of 7 in JSON, or OK in text mode. It uses no applicant records. Exit code 0 means the expected reply was received. A failed check can indicate missing settings, authentication problems, unsupported parameters, an unexpected reply or an invalid score. Inspect the recorded status and error before retrying.

An optional tool check **replaces** the score probe for that invocation. It requests one synthetic tool call and never executes it.

```sh
python scripts/test_connections.py --config chat-default --tool
```

Only `--all` tries every configuration, including effort variants. The default invocation without arguments is offline. A successful synthetic check does not establish support for other tools, modes or reasoning settings.

## Pick one output contract

Choose one `output_mode` per configuration. Use the same mode within a matched comparison. If a deployment rejects it, record the failure and explicitly select a compatible configuration for a separate run.

| Mode | What goes to the endpoint | Local validation |
| --- | --- | --- |
| `native_schema` | Provider-specific JSON Schema format | Strict Pydantic validation |
| `json_mode` | OpenAI JSON object format | Strict Pydantic validation |
| `prompt_only` | Caller-supplied instructions only | Strict Pydantic validation |
| `text` | Caller-supplied instructions only | Nonempty text, no schema |

For JSON modes, supply a Pydantic response class. Include the JSON instruction yourself, especially for JSON mode and prompt-only configurations. The client leaves prompt wording unchanged. `ScoreOnly` accepts exactly one integer score between 1 and 10. `ScoreWithReason` also requires a justification string. A requested justification is a separate response field from provider-returned reasoning.

```python
from src.llm import ScoreOnly, create_client

def check_one_score():
    client = create_client("responses-default")
    result = client.generate(
        messages=[{"role": "user", "content": 'Return only this JSON object: {"score": 7}'}],
        response_schema=ScoreOnly,
        context={"purpose": "connection_test"},
    )
    return result.parsed.score if result.status == "ok" else result.status
```

Calling this example sends one live request. Keep identifiers and analysis fields in `context`. They stay out of model messages. For a study, record the case ID, source fingerprint, run revision, prompt ID and repetition there. Include a single leading system message when needed. Claude places that message in its separate system field. Responses sends a leading text system message as `instructions` and labels role-based input items with `"type": "message"`. SP00 omits `instructions`. The adapter preserves native reasoning, function call and tool output items across turns. Chat Completions keeps the system message in the message list.

## Reasoning and tool calls

- A null temperature, top-p or effort leaves that parameter out. The server may apply its own defaults. Explicit zero temperature is preserved.
- Responses maps `reasoning_effort` and optional `reasoning_summary` to the reasoning object. Chat Completions uses `reasoning_effort`. Claude maps effort to adaptive thinking or accepts a separate manual `thinking_budget_tokens` below the output limit. The two Claude settings are mutually exclusive. Verify the selected deployment supports the requested settings. Effort names do not imply equal compute across vendors.
- Pass `tools` as a list of function definitions containing `name`, `description` and `parameters` (a JSON Schema object). The adapters translate these definitions. A tool request returns `tool_call` and the received call blocks. No execution loop runs here. Follow-up tool histories use the selected API's native message format.
- The client saves only reasoning fields the provider returns. An empty list cannot tell us whether a model used internal reasoning.

## Provider summaries

To compare two effort settings, add entries like these to the `configurations` list of `configs/llm_configurations.json`. Use an existing model ID from your catalogue. The SDK handles summaries separately from the scoring prompt, without an extra request.

```json
{
  "configurations": [
    {"id": "example-low", "model_id": "azure-responses", "reasoning_effort": "low", "reasoning_summary": "auto"},
    {"id": "example-medium", "model_id": "azure-responses", "reasoning_effort": "medium", "reasoning_summary": "auto"}
  ]
}
```

| API | Behavior with `reasoning_summary` set to `auto` |
| --- | --- |
| Responses | Sends `reasoning.summary = "auto"`. Collects text from each reasoning item's summary array. This API also accepts the configuration values `concise` and `detailed` on supported models. |
| Anthropic Messages | Sends `thinking.display = "summarized"` with adaptive thinking or an explicit manual budget. Reads visible thinking text and skips empty or redacted blocks. Effort `none` requests disabled thinking on compatible models and cannot be combined with a summary. |
| Chat Completions | Collects summaries returned by the service. There is no portable request field for this option. The client sends the requested effort and leaves the message unchanged. |

For Chat Completions, the extractor looks for `message.reasoning_summary`, `message.reasoning.summary` or labeled summary entries in `message.reasoning_details`. [Grok](https://docs.grok.com/developers/advanced-api-usage/deferred-chat-completions) also uses `message.reasoning_content` for summaries, recognized by family `Grok` or model ID `grok-4.7`. Other providers can use that field for different content. The original response remains available in the call log. Omitting the summary setting leaves the request unchanged and still records any returned summary.

### Interpret the logs

Each call JSON and `attempts.csv` record the following fields. The experiment also joins these fields to `results.csv` and `results.jsonl` by `request_id`.

| Field | Meaning |
| --- | --- |
| `reasoning_effort_requested` | Configured value, also available under the original `reasoning_effort` column in the experiment tables. |
| `reasoning_effort_reported` | Effort in the provider reply. The service might echo the request. |
| `reasoning_effort_effective` | Set only for an explicit `effective_reasoning_effort` or `reasoning.effective_effort` in the reply. Otherwise unknown. |
| `reasoning_summary_requested` | The configuration asked for a summary. |
| `reasoning_summary_sent` | The outgoing HTTP body contained a summary option. Chat Completions can return text even when this is false. |
| `reasoning_summary_received` | A nonempty summary was returned. Signatures and encrypted items alone do not count. |
| `reasoning_summary_text`, `reasoning_summary_source` | Joined summary text and the provider field it came from. |
| `reasoning_tokens` | Reported reasoning or thinking token count. Zero is retained. A missing count stays blank. |

Check `summary.json` for attempt counts with summaries requested, sent and received, plus known reasoning tokens and missing counts. The summary is provider-generated information about the response. It cannot establish why a score changed. Avoid inferring effort from token counts or missing summaries. Verify deployment-specific behavior before comparing settings. For example, [DeepSeek's Chat Completions API](https://api-docs.deepseek.com/api/create-chat-completion/) documents a mapping of `medium` to `high`. A hosted endpoint may differ.

## Audit an attempt

Each connection probe writes a separate JSON file in the ignored `outputs/llm/` directory. The CLI prints the filename. Preflight configuration failures make no request. Test logs use a purpose tag so they can be excluded from study results.

| Fields | How to use them |
| --- | --- |
| `request_id`, `started_at`, `configuration_id`, `settings`, `context` | Join the local attempt to a case, configuration, deployment and SDK version. |
| `raw_request`, `raw_response` | Inspect the serialized request body and returned JSON body or error text. Headers are excluded. Bodies are stored as JSON values with credential redaction, so whitespace and byte order are not preserved. |
| `status`, `error`, `http_status`, `provider_request_id`, `latency_ms` | Distinguish transport failures, invalid answers, refusals, incomplete replies and tool calls. |
| `content`, `parsed`, `reasoning`, `tool_calls`, `usage`, `finish_reason` | Inspect the response and provider-specific usage details. Treat missing counts as unknown. |

Use only validated `ok` scores for scoring. Report failures separately. Keep logs private. They can contain all supplied documents and provider-returned text. The logger redacts the configured API key and common credential fields, but cannot identify arbitrary secrets embedded in prompts.

## Testing and scope

Run `python -m unittest discover -s tests -v`. The [connection tests](../tests/test_llm.py) exercise actual SDK request serialization with mock HTTP responses. They require no live credentials. The [experiment runner](08-experiment-runner.md) uses a single direct request per scheduled case.

Provider references include [Azure OpenAI v1](https://learn.microsoft.com/azure/ai-foundry/openai/api-version-lifecycle), [Claude in Foundry](https://learn.microsoft.com/azure/ai-foundry/foundry-models/how-to/use-foundry-models-claude), [OpenAI structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs) and [Claude schema rules](https://platform.claude.com/docs/en/build-with-claude/structured-outputs/schema-rules).
