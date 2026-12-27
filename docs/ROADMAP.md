# Simulator roadmap

This is the active implementation sequence for the local-first research simulator. See [scope, UI and stack decisions](SIMULATOR_ROADMAP.md). Keep the [historical SOS roadmap](legacy/README.md) separate from simulator gates.

| Phase | Status | Deliverable and exit criteria |
| --- | --- | --- |
| 0. Scope and fixtures | **Implemented** | Default loopback workbench, offline CLI, version 1 scenario schema, bundled Flood v1 and path-specific validation. Verify valid fixture and invalid edge, event, duplicate ID and horizon handling. Publish metric definitions. |
| 1. Engine and baseline | **Implemented** | Deterministic event clock, directed routes, nearest eligible reachable strategy and JSON/CSV exports. Flood v1 replay, closures, interruption, resource limits and unserved reasons are covered by tests. |
| 2. Optimization | Planned | OR-Tools allocation and independent validator. Use the same constraints and inputs as baseline. Compare known small cases and expose infeasible and timeout results. |
| 3. Multi-agent | Planned | Typed LangGraph graph, fixture adapter, optional local/cloud adapters and audit trace. Verify missing input, invalid IDs, bad outputs, stale references, timeout and fallback. |
| 4. Product UI | Planned | Scenarios, Run and Results views; version editing, graph/timeline review and exports. Verify responsive keyboard and browser workflows. |
| 5. Research package | Planned | Frozen paired experiments, run manifests, metrics, charts, failure cases and limits. Reproduce a selected fixture comparison. Distinguish live-model, fallback and fixture cohorts. |
| 6. Optional private hosting | Planned | Vercel frontend, Render backend and Neon schema. Verify access controls, cold start and budget constraints. Local runner stays available for batches and outages. |

[Phase 1 architecture](PHASE_1_ARCHITECTURE.md) defines the clock, routing policy, run contract and acceptance cases.

**Next milestone:** implement bounded OR-Tools allocation and the independent candidate validator. Run it against the built-in baseline on matched scenarios and record constraint violations, infeasibility and solver status. See the [measured Phase 1 baseline](BENCHMARK_REPORT.md).
