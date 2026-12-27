# AI architecture

**Status:** planned for Phase 3. Phase 0 has no LLM adapter, LangGraph graph or model network calls.

| Stage | Inputs | Allowed output |
| --- | --- | --- |
| Incident Intelligence | Synthetic observations, known evidence IDs and uncertain needs | Possible links, flags, evidence references and a bounded urgency suggestion |
| Resource and Route | Frozen team, facility and road snapshots | Eligible options and deterministic travel costs from read-only tools |
| Rescue Coordinator | Validated evidence, eligible options and policy bounds | Allowed priority recommendation and evidence-based rationale |

Use typed Pydantic state and a bounded LangGraph run. The two advisory stages can reuse one model. The resource stage, routing, optimizer and candidate validation remain deterministic. The same solver is used for optimizer-only and agent-assisted experiments.

### Provider modes and fallback

- Default `fixture` uses deterministic outputs. A local Ollama mode is optional.
- An eligible unbilled Gemini project is the free hosted option. The preferred authorized hosted chain is Grok, then Gemini, then deterministic rules. Grok remains disabled by default. [Product specification](SIMULATOR_ROADMAP.md)
- Check all IDs and claims against the frozen snapshot. Bound calls and time. Missing keys, timeouts, invalid structures and stale evidence must produce a clear result. Invalid advice cannot update the simulated state.
- Record the configured and effective provider/model, validation outcome, evidence IDs, versions and fallback reason. For benchmarks, pin each live cohort and report fallback separately. An agent fixture run is test coverage, not measured live AI performance.

See [Guardrails](GUARDRAILS.md), [Security](SECURITY.md) and [Benchmark report](BENCHMARK_REPORT.md).
