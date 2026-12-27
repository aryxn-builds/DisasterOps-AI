# System design

## Implemented Phase 0

A researcher opens the default workbench or uses the offline CLI. The catalogue loads a packaged fixture by known ID. Scenario validation applies strict schema rules, then checks duplicate IDs, graph references, node references, event targets and the time horizon. The response is a summary or field-level issues. Validating a custom scenario does not save it or change bundled fixtures. The server does not run the scenario.

## Planned runtime

1. Select a scenario version and seed. Freeze the input document and produce a manifest with the scenario hash.
2. Execute incident arrivals and disruptions with a simulated clock, ordered by minute, event type and stable ID. Maintain independent state for each policy.
3. Update directed-edge reachability, team availability and facility capacity. Process pending work and record interruptions explicitly.
4. Ask the selected planner for a candidate. Apply the same hard constraints to the baseline, optimizer and agent-assisted optimizer. A separate validator confirms eligibility, team availability, capacity and reachability before assignments change simulated state.
5. Record accepted choices, unserved reasons, solver state, invalid suggestions and fallback. Generate JSON/CSV and a browser-readable timeline. Re-run a prior seed without mutating the original inputs.

Preserve run identity and idempotency at the hosted comparison boundary. Treat failures, unknowns and infeasibility as explicit outcomes. See [API contracts](API_CONTRACTS.md) and [Benchmark report](BENCHMARK_REPORT.md).
