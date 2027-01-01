# Simulator modules

| Module | Status and responsibility |
| --- | --- |
| Scenario catalogue and validation | Implemented. Bundled selection, typed JSON, CLI and local HTTP checks. |
| Event engine and routing | Implemented in Phase 1. Deterministic clock, directed/open graph routes and explicit unreachable states. |
| Allocation | Nearest-reachable baseline and bounded OR-Tools optimization implemented. Independent batch validation checks all optimizer proposals before simulated reservations. |
| Advisory agents | Implemented in Phase 3. Typed LangGraph stages, synthetic observation evidence, deterministic route assessments, bounded recommendations and fixture/live provider adapters. |
| Research workbench | Implemented in Phase 4. Local scenario versions, run/replay, history, strategy comparison and JSON/CSV exports. |
| Research cohort and private hosting | Planned in Phases 5 and 6. |

See [Roadmap](ROADMAP.md), [Architecture](ARCHITECTURE.md) and [AI architecture](AI_ARCHITECTURE.md). The root SOS intake, hospital and routing modules are described in the repository root [module specifications](../../docs/MODULE_SPECIFICATIONS.md).
