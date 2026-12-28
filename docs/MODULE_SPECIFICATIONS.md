# Simulator modules

| Module | Status and responsibility |
| --- | --- |
| Scenario catalogue and validation | Implemented. Bundled selection, typed JSON, CLI and local HTTP checks. |
| Event engine and routing | Implemented in Phase 1. Deterministic clock, directed/open graph routes and explicit unreachable states. |
| Allocation | Nearest-reachable baseline and bounded OR-Tools optimization implemented. Independent batch validation checks all optimizer proposals before simulated reservations. |
| Advisory agents | Implemented in Phase 3. Typed LangGraph stages, synthetic observation evidence, deterministic route assessments, bounded recommendations and fixture/live provider adapters. |
| Research workspace | Planned. Local run/replay, results and paired benchmarks, JSON/CSV exports and optional private host. |

See [Roadmap](ROADMAP.md), [Architecture](ARCHITECTURE.md) and [AI architecture](AI_ARCHITECTURE.md). Former SOS intake, hospital and routing modules are recorded in [the legacy module specifications](legacy/README.md).
