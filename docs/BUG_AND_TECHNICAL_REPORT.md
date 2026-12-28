# Bug and technical report

Record reproducible findings here with ID, affected surface, status, fix or decision, and verification. Keep defect counts separate from scope that has yet to be built.

| ID | Finding | Status and evidence |
| --- | --- | --- |
| SIM-B01 | Literal version validation accepted JSON `true` as version 1 in the initial implementation. | Fixed with a strict bounded integer. HTTP regression checks reject booleans and unsupported versions. |
| SIM-B02 | The former default entry point started the PostgreSQL-backed SOS prototype and exposed legacy routes. | Resolved for the simulator. The default starts offline, and smoke tests verify that old auth/SMS/consent route families are absent. The full legacy entry point is recoverable from the Git archive. |
| SIM-B03 | A transfer interrupted after minute 2 contact recorded the successful retry at minute 3 as the response. | Fixed. Both strategies preserve first contact in served and unserved outcomes. Regression checks verify served-only statistics. |
| SIM-B04 | Repeated object properties overwrote earlier values at CLI and HTTP ingestion. | Fixed. Both entry points reject `duplicate_key`, including nested and escaped repetitions, without exposing submitted values or arbitrary key names. |
| SIM-B05 | Choosing an immediately shorter trip put a team's vehicle at a one-way destination and stranded another incident. | Fixed for the reproduced case. A bounded two-trip check can select another facility or reverse the trip order. The reproducer now serves both incidents. Horizon and facility capacity checks still apply. |
| SIM-T01 | Event execution, routing and exports were pending after Phase 0. | Phase 1 addressed them. Phase 2 implemented the OR-Tools policy and independent candidate validator. See [Roadmap](ROADMAP.md). |
| SIM-T02 | Agent modes and hosted persistence/access controls are planned. | They are not enabled on the default application. Phase 3/6. |
| SIM-T03 | Existing dependencies emit a FastAPI TestClient HTTPX deprecation warning in this environment. | Keep dependency change separate; record any affected behavior in [Testing strategy](../TESTING_STRATEGY.md). |
| SIM-T04 | The earlier sandbox denied access to legacy Alembic and pg8000 dependencies. | Historical legacy PostgreSQL run was blocked. The simulator runtime and active suite now exclude these archived dependencies. |
| SIM-T05 | Live model behavior and quota depend on the selected provider and account configuration. | Phase 3 transport and fallback were verified with mocked responses. Live Ollama, Grok and Gemini runs remain unverified. See [the fixture benchmark](BENCHMARK_REPORT.md#phase-3-fixture-comparison). |

Historical fixes and known limitations, including the earlier browser SOS recovery work, are in [the SOS archive](legacy/README.md). The simulator's measured validation costs and unrun research metrics are in the [Benchmark report](BENCHMARK_REPORT.md).

Phase 2 solves one current planning batch at a time. Its optimal solver status refers to that batch. The rerun found one Flood variant where nearest reachable served 23 units and OR-Tools served 22. The trace passed the feasibility audit. This is a coverage limitation of the tick-based strategy. Larger scenarios can hit solver limits and use the traced nearest-reachable fallback. See the [recheck](BENCHMARK_REPORT.md#phase-1-and-2-recheck) and [Phase 2 architecture](PHASE_2_ARCHITECTURE.md).
