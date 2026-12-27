# Bug and technical report

Record reproducible findings here with ID, affected surface, status, fix or decision, and verification. Keep defect counts separate from scope that has yet to be built.

| ID | Finding | Status and evidence |
| --- | --- | --- |
| SIM-B01 | Literal version validation accepted JSON `true` as version 1 in the initial implementation. | Fixed with a strict bounded integer. HTTP regression checks reject booleans and unsupported versions. |
| SIM-B02 | The former default entry point started the PostgreSQL-backed SOS prototype and exposed legacy routes. | Resolved for the simulator. The default starts offline, and smoke tests verify that old auth/SMS/consent route families are absent. The legacy entry point remains separately available. |
| SIM-T01 | Scenario validation exists. Event execution, routing, candidate validation and simulation exports are pending. | Phase 1/2 scope. See [Roadmap](ROADMAP.md). |
| SIM-T02 | Agent modes and hosted persistence/access controls are planned. | They are not enabled on the default application. Phase 3/6. |
| SIM-T03 | Existing dependencies emit a FastAPI TestClient HTTPX deprecation warning in this environment. | Keep dependency change separate; record any affected behavior in [Testing strategy](../TESTING_STRATEGY.md). |
| SIM-T04 | The current sandbox denies reading the existing Alembic and pg8000 dependency directories. | Legacy PostgreSQL setup could not complete in this environment. The SQLite API/Chromium and Phase 0 checks passed separately. Rerun legacy PostgreSQL in an environment with installed readable dependencies. |

Historical fixes and known limitations, including the earlier browser SOS recovery work, are in [the SOS archive](legacy/INDEX.md) and [original audit](../AUDIT.md). The simulator's measured validation costs and unrun research metrics are in the [Benchmark report](BENCHMARK_REPORT.md).
