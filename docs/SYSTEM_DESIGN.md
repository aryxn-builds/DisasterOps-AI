# System design

## Implemented Phase 0

A researcher opens the default workbench or uses the offline CLI. The catalogue loads a packaged fixture by known ID. Scenario validation applies strict schema rules, then checks duplicate IDs, graph references, node references, event targets and the time horizon. The response is a summary or field-level issues. Validating a custom scenario does not save it or change bundled fixtures. The server does not run the scenario.

## Implemented Phase 1

1. Validate the input scenario and record its hash, seed, horizon and strategy version in the manifest.
2. Advance the integer-minute clock. Finish trips due at the current minute, apply road, team and facility changes, then queue incident arrivals.
3. Reconsider pending incidents using urgency, arrival and stable IDs. Check team capability/availability, both route legs, care level, facility capacity and the horizon before reserving demand.
4. Requeue interruptions with an explicit reason and release their reservations. Completed demand consumes capacity, and the team is next available at the destination.
5. Export incident outcomes and the timeline with scenario and manifest files. Repeating a scenario and seed leaves the original inputs intact and reproduces the outputs.

The optimizer, independent candidate validator, agent advice and hosted comparison idempotency belong to later phases. See [Phase 1 architecture](PHASE_1_ARCHITECTURE.md) and [Benchmark report](BENCHMARK_REPORT.md).
