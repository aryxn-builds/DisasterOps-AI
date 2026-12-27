# Agent handover

DisasterOps AI is now a **local-first multi-agent disaster simulation research project**. Start at [README](README.md) and [Roadmap](docs/ROADMAP.md). The older SOS prototype is preserved in a [Git archive](docs/legacy/README.md). Its device and gateway work does not gate simulation development.

## What exists

- `python server.py` runs the simulator workbench on loopback. `python -m disasterops.simulator list|validate|schema` is the offline CLI.
- `disasterops/simulator/schema.py` owns the version 1 synthetic scenario contract and cross-record validation. `fixtures/flood-v1.json` is the small benchmark fixture.
- `disasterops/simulator/api.py` serves the bundled catalogue, scenario, JSON Schema and validation endpoint under `/api/v1/sim`.
- Phase 0 has no run engine, model calls or simulator database migration. Phase 1 starts with the seeded event queue and a nearest reachable baseline. Industry and clinical claims are outside scope.

## Where to find decisions

| Topic | Owner |
| --- | --- |
| Current and next phase | [Roadmap](docs/ROADMAP.md), [Requirements](docs/REQUIREMENTS.md) |
| Implementation and deployment boundaries | [Architecture](docs/ARCHITECTURE.md), [Phase 1 architecture](docs/PHASE_1_ARCHITECTURE.md), [System design](docs/SYSTEM_DESIGN.md), [Deployment](docs/DEPLOYMENT.md) |
| Interfaces and persistence | [API contracts](docs/API_CONTRACTS.md), [Data schema](docs/DATA_SCHEMA.md) |
| Agents and model fallback | [AI architecture](docs/AI_ARCHITECTURE.md) |
| Screens and interaction | [User flow](docs/USER_FLOW.md), [Product and UI specification](docs/SIMULATOR_ROADMAP.md) |
| Safety and trust | [Guardrails](docs/GUARDRAILS.md), [Security](docs/SECURITY.md) |
| Evidence, findings and tradeoffs | [Benchmark report](docs/BENCHMARK_REPORT.md), [Bug and technical report](docs/BUG_AND_TECHNICAL_REPORT.md), [Decisions](docs/DECISIONS.md), [Changelog](CHANGELOG.md) |

## Update checklist

- Update the roadmap, requirement status and changelog when a phase or capability changes.
- Update the schema/API and architecture owners for changes to types, migrations, environment variables, provider policy or trust boundaries. Record durable choices in [Decisions](docs/DECISIONS.md).
- Update the user flow when screens or behaviors change. Add a reproducible test and update the bug report when fixing a defect.
- Record only executed benchmarks with the command, fixture, environment and result. Mark skipped or pending measurements explicitly.
- Keep the pre-Phase-0 [design snapshot](docs/SIMULATOR_ROADMAP.md) and PDF as design history. The current roadmap and owning docs describe implementation status.
