# Simulator roadmap

This is the active implementation sequence for the local-first research simulator. See [scope, UI and stack decisions](SIMULATOR_ROADMAP.md). Keep the [historical SOS roadmap](legacy/README.md) separate from simulator gates.

| Phase | Status | Deliverable and exit criteria |
| --- | --- | --- |
| 0. Scope and fixtures | **Implemented** | Default loopback workbench, offline CLI, version 1 scenario schema, bundled Flood v1 and path-specific validation. Verify valid fixture and invalid edge, event, duplicate ID and horizon handling. Publish metric definitions. |
| 1. Engine and baseline | Planned | Seeded event clock, directed routes, nearest eligible reachable team strategy and JSON/CSV exports. Demonstrate repeatability, closures, unavailable resources and unserved reasons. |
| 2. Optimization | Planned | OR-Tools allocation and independent validator. Use the same constraints and inputs as baseline. Compare known small cases and expose infeasible and timeout results. |
| 3. Multi-agent | Planned | Typed LangGraph graph, fixture adapter, optional local/cloud adapters and audit trace. Verify missing input, invalid IDs, bad outputs, stale references, timeout and fallback. |
| 4. Product UI | Planned | Scenarios, Run and Results views; version editing, graph/timeline review and exports. Verify responsive keyboard and browser workflows. |
| 5. Research package | Planned | Frozen paired experiments, run manifests, metrics, charts, failure cases and limits. Reproduce a selected fixture comparison. Distinguish live-model, fallback and fixture cohorts. |
| 6. Optional private hosting | Planned | Vercel frontend, Render backend and Neon schema. Verify access controls, cold start and budget constraints. Local runner stays available for batches and outages. |

[Phase 1 architecture](PHASE_1_ARCHITECTURE.md) defines the clock, routing policy, run contract and acceptance cases.

**Next milestone:** run the bundled scenario through the event clock and nearest-reachable allocation. Verify the output with hand-checkable synthetic cases and record the first simulation metrics. Phase 0 validation timings are already defined separately in the [Benchmark report](BENCHMARK_REPORT.md).
