# AI architecture

Phase 3 adds a typed LangGraph workflow to the local CLI. The simulator invokes it at planning ticks with eligible incidents. `run --strategy agent-assisted` selects it, and `compare --include-agent` runs it alongside the existing two strategies with independent simulation state.

| Stage | Inputs | Allowed output |
| --- | --- | --- |
| Incident Intelligence | Typed synthetic observations linked to known incidents | Missing or conflicting evidence flags and a supported priority recommendation with evidence IDs |
| Resource and Route | Read-only route options from the current planning snapshot | Eligible team and facility IDs and deterministic minimum travel times for shortlisted incidents |
| Rescue Coordinator | Validated evidence, route assessments and policy bounds | Endorsed recommendations and a structured rationale |

The graph uses typed state and frozen Pydantic evidence and output records. The two advisory stages use the same configured provider chain. The resource stage is deterministic. Neither advisory node can execute tools, edit incident records or reserve resources. Agent assistance supplies priority weights to the same solver and independent candidate validator used by optimization alone.

### Evidence and priority rules

[The observation sidecar](DATA_SCHEMA.md#phase-3-observations-and-agent-trace) links reports to existing incidents. Evidence becomes visible at its recorded minute and expires after 30 simulated minutes. Missing or conflicting fresh urgency signals block a recommendation. A consistent higher signal may raise the planning priority by one level. The source incident's urgency remains available in the results. The advisor considers up to 12 recommendations per batch and cites up to eight observations per recommendation.

Both advisory stages validate the complete reply against a strict schema and the current snapshot. They reject stale snapshot IDs, invented incident or evidence IDs, duplicated keys or incident recommendations, unsupported priorities and extra fields. The coordinator can endorse a subset of the intelligence findings. The `agent_decision` trace carries effective priorities, provider outcomes and deterministic route assessments. The optimizer trace reports subsequent solver and validation outcomes.

### Provider modes and fallback

| `LLM_MODE` | Effective chain | Configuration |
| --- | --- | --- |
| `fixture` (default) | Deterministic fixtures | No credentials or provider connection |
| `ollama` | Local Ollama, then rules | `OLLAMA_MODEL`, optional `OLLAMA_BASE_URL` (default `http://127.0.0.1:11434`) |
| `gemini` | Gemini, then rules | `ALLOW_HOSTED_LLM=true`, `GEMINI_API_KEY`, `GEMINI_MODEL` |
| `hosted` | Grok, Gemini, then rules | `ALLOW_HOSTED_LLM=true`. Grok additionally requires `ALLOW_GROK=true`, `XAI_API_KEY` and `XAI_MODEL`. Gemini requires its own key and model. |

Set environment variables in the CLI process. Choose exact schema-capable model IDs. Only enable hosted modes on an authorized project with verified quota and billing settings. This code cannot inspect provider billing settings. When no provider returns valid advice, deterministic rules preserve the simulator's base priorities. With no supported evidence, the graph skips provider calls.

Live requests have a run-wide budget of eight attempts, four seconds per request and a 32 KiB response limit. The Ollama URL is restricted to loopback HTTP. Hosted requests use fixed HTTPS endpoints. Manifests record the configured models and graph version. Provider attempts record the model revision reported by the service when available, validation status and fallback cause. Raw prompts, raw replies and credentials are excluded. Disable third-party LangGraph tracing around graph execution.

Provider wire contracts are documented by [Grok](https://docs.grok.com/developers/model-capabilities/text/structured-outputs), [Gemini](https://aistudio.google.com/api-reference/generate-content) and [Ollama](https://docs.ollama.com/capabilities/structured-outputs). Fixture measurements describe deterministic policy behavior. Live model performance requires a separate measured cohort.

See [Guardrails](GUARDRAILS.md), [Security](SECURITY.md) and [Benchmark report](BENCHMARK_REPORT.md).
