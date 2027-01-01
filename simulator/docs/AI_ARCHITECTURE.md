# AI architecture

Phase 3 adds a typed LangGraph workflow to the local CLI. The simulator invokes it at planning ticks with eligible incidents. `run --strategy agent-assisted` selects it, and `compare --include-agent` runs it alongside the existing two strategies with independent simulation state.

| Stage | Inputs | Allowed output |
| --- | --- | --- |
| Incident Intelligence | Typed synthetic observations linked to known incidents | Missing or conflicting evidence flags and a supported priority recommendation with evidence IDs |
| Resource and Route | Read-only route options from the current planning snapshot | Eligible team and facility IDs and deterministic minimum travel times for shortlisted incidents |
| Rescue Coordinator | Validated evidence, route assessments and policy bounds | Endorsed recommendations and a structured rationale |

The graph uses typed state and frozen Pydantic evidence and output records. The two advisory stages use the same configured provider chain. The resource stage is deterministic. Neither advisory node can execute tools, edit incident records or reserve resources. Agent assistance supplies priority weights to the same solver and independent candidate validator used by optimization alone.

### Evidence and priority rules

[The observation sidecar](DATA_SCHEMA.md#phase-3-observations-and-agent-trace) links reports to existing incidents. CLI and Python runs share validation for scenario identity, unique observation IDs, incident references and the incident's arrival-to-horizon window. The simulation binds the validated evidence before planning. Evidence becomes visible at its recorded minute and expires after 30 simulated minutes. Missing or conflicting fresh urgency signals block a recommendation. A consistent higher signal may raise the planning priority by one level. The source incident's urgency remains available in the results. The advisor considers up to 12 recommendations per batch and cites up to eight observations per recommendation.

Both advisory stages validate the complete reply against a strict schema and a stage-specific token derived from the current planning snapshot and scenario contents. They reject stale or cross-stage replies, invented incident or evidence IDs, duplicate keys or incident recommendations, unsupported priorities and extra fields. The coordinator can endorse a subset of the intelligence findings. The `agent_decision` trace carries effective priorities, provider outcomes, live call usage and deterministic route assessments. The optimizer trace reports subsequent solver and validation outcomes.

### Provider modes and fallback

| `LLM_MODE` | Effective chain | Configuration |
| --- | --- | --- |
| `fixture` (default) | Deterministic fixtures | No credentials or provider connection |
| `rules` | Deterministic evidence policy | Uses the same observation sidecar and priority rules without generating or parsing a fixture reply |
| `ollama` | Local Ollama, then base priorities | `OLLAMA_MODEL`, optional `OLLAMA_BASE_URL` (default `http://127.0.0.1:11434`), optional `OLLAMA_TIMEOUT_SECONDS` |
| `gemini` | Gemini, then base priorities | `ALLOW_HOSTED_LLM=true`, `GEMINI_API_KEY`, `GEMINI_MODEL` |
| `hosted` | Grok, Gemini, then base priorities | `ALLOW_HOSTED_LLM=true`. Grok additionally requires `ALLOW_GROK=true`, `XAI_API_KEY` and `XAI_MODEL`. Gemini requires its own key and model. |

Set environment variables in the CLI process. Choose exact schema-capable model IDs. Hosted modes need an authorized project with verified quota and billing settings. A live stage that exhausts its provider chain preserves the simulator's base priorities. Explicit `rules` mode uses evidence to raise eligible priorities and provides a matched cohort for fixture experiments. With no supported evidence, the graph skips provider calls.

Each simulation owns up to eight live attempts, including failed calls. Reusing an advisor starts a new budget for each run. Hosted requests have a four-second deadline. Loopback Ollama defaults to 30 seconds per request and accepts a whole number from 1 to 60 in `OLLAMA_TIMEOUT_SECONDS`. An invalid timeout skips the local call and records fallback. Every request enforces independent 32 KiB limits for wire and decoded bytes. The adapter accepts identity and single-member gzip responses. Malformed or unsupported encodings use the normal fallback. Ollama uses literal loopback HTTP destinations and hosted adapters use fixed HTTPS endpoints. Credentials are validated before request construction. Manifests record sanitized configured model IDs, graph version and actual calls. The trace records `base_priorities` for an exhausted provider chain. The graph disables third-party tracing around execution.

Ollama returns a compact stage-bound token and a list of incident IDs with a 192-token output cap. The server validates the token, duplicates and membership before restoring the corresponding prevalidated urgency and evidence. The Ollama prompt version and deadline are included in its run manifest. Hosted adapters continue to validate complete structured recommendations.

Provider wire contracts are documented by [Grok](https://docs.grok.com/developers/model-capabilities/text/structured-outputs), [Gemini](https://aistudio.google.com/api-reference/generate-content) and [Ollama](https://docs.ollama.com/capabilities/structured-outputs). Fixture measurements describe deterministic policy behavior. Live model performance requires a separate measured cohort.

See [Guardrails](GUARDRAILS.md), [Security](SECURITY.md) and [Benchmark report](BENCHMARK_REPORT.md).
