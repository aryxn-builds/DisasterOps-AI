# Simulator roadmap

This is the active implementation sequence for the local-first research simulator. See [scope, UI and stack decisions](SIMULATOR_ROADMAP.md). Keep the [historical SOS roadmap](legacy/README.md) separate from simulator gates.

| Phase | Status | Deliverable and exit criteria |
| --- | --- | --- |
| 0. Scope and fixtures | **Implemented** | Default loopback workbench, offline CLI, version 1 scenario schema, bundled Flood v1 and path-specific validation. Verify valid fixture and invalid edge, event, duplicate ID and horizon handling. Publish metric definitions. |
| 1. Engine and baseline | **Implemented** | Deterministic event clock, directed routes, nearest eligible reachable strategy and JSON/CSV exports. Flood v1 replay, closures, interruption, resource limits and unserved reasons are covered by tests. |
| 2. Optimization | **Implemented** | Bounded OR-Tools planning, independent batch validation and explicit solver status/fallback. Verified a known small optimum and paired replay on Flood v1. |
| 3. Multi-agent | **Implemented** | Three typed LangGraph stages, fixture mode, optional Ollama and Grok/Gemini adapters, bounded evidence-backed priorities, trace and fallback. Offline and mock transport checks passed. Live model runs await a configured provider. |
| 4. Product UI | Planned | Scenarios, Run and Results views; version editing, graph/timeline review and exports. Verify responsive keyboard and browser workflows. |
| 5. Research package | Planned | Frozen paired experiments, run manifests, metrics, charts, failure cases and limits. Reproduce a selected fixture comparison. Distinguish live-model, fallback and fixture cohorts. |
| 6. Optional private hosting | Planned | Vercel frontend, Render backend and Neon schema. Verify access controls, cold start and budget constraints. Local runner stays available for batches and outages. |

[Phase 1 architecture](PHASE_1_ARCHITECTURE.md) defines the clock, routing policy, run contract and acceptance cases.

The [pre-Phase 3 recheck](BENCHMARK_REPORT.md#phase-1-and-2-recheck) covers first-response timestamps, duplicate scenario JSON properties, one-way dead-end repair and paired replay.

**Next milestone:** build the Scenarios, Run and Results UI around the three-strategy workflow. See the [Phase 3 fixture comparison](BENCHMARK_REPORT.md#phase-3-fixture-comparison).
