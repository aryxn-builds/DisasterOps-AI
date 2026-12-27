# Bug and technical report

Record reproducible findings here with ID, affected surface, status, fix or decision, and verification. Keep defect counts separate from scope that has yet to be built.

| ID | Finding | Status and evidence |
| --- | --- | --- |
| SIM-B01 | Literal version validation accepted JSON `true` as version 1 in the initial implementation. | Fixed with a strict bounded integer. HTTP regression checks reject booleans and unsupported versions. |
| SIM-B02 | The former default entry point started the PostgreSQL-backed SOS prototype and exposed legacy routes. | Resolved for the simulator. The default starts offline, and smoke tests verify that old auth/SMS/consent route families are absent. The full legacy entry point is recoverable from the Git archive. |
| SIM-T01 | Event execution, routing and exports were pending after Phase 0. | Phase 1 addressed them. OR-Tools and the independent candidate validator remain Phase 2 work. See [Roadmap](ROADMAP.md). |
| SIM-T02 | Agent modes and hosted persistence/access controls are planned. | They are not enabled on the default application. Phase 3/6. |
| SIM-T03 | Existing dependencies emit a FastAPI TestClient HTTPX deprecation warning in this environment. | Keep dependency change separate; record any affected behavior in [Testing strategy](../TESTING_STRATEGY.md). |
| SIM-T04 | The earlier sandbox denied access to legacy Alembic and pg8000 dependencies. | Historical legacy PostgreSQL run was blocked. The simulator runtime and active suite now exclude these archived dependencies. |

Historical fixes and known limitations, including the earlier browser SOS recovery work, are in [the SOS archive](legacy/README.md). The simulator's measured validation costs and unrun research metrics are in the [Benchmark report](BENCHMARK_REPORT.md).
