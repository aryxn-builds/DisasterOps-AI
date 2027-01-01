# Phase 1 architecture

Phase 1 adds one offline execution path to the scenario contract established in Phase 0. Given a validated synthetic scenario, it produces a deterministic nearest-reachable run, trace and export. No scenario schema change or external service is required. Full browser run controls remain part of the product UI phase. See the [implemented modules](ARCHITECTURE.md#implemented-phase-1) and [measured baseline](BENCHMARK_REPORT.md#measured-in-phase-1).

```mermaid
flowchart LR
    CLI[Local CLI] --> Schema[Scenario v1 validation]
    Schema --> Engine[Integer-minute event clock]
    Engine --> Routes[Open directed road graph]
    Routes --> Planner[Nearest reachable policy]
    Planner --> Engine
    Engine --> Results[Outcomes and event trace]
    Results --> Export[Scenario and manifest JSON, results JSON and CSV]
```

## Clock and state

- Run from minute 0 through the horizon inclusive. At a minute, record existing incident arrivals by teams and complete trips first. Apply external events in stable type/ID order, considering their final state before assignment. Then queue incident arrivals and plan pending work. A zero-duration assignment completes in the same minute.
- The seed is retained in the manifest. The Phase 1 baseline makes no random choices on a fixed scenario. Sort incidents by critical, urgent, routine, then arrival minute and ID. Route and team ties use stable IDs.
- Track team position, team availability, active trip, facility occupied units and reserved units. A completed team is released at the destination facility. One trip represents all demand for one incident. Bed occupancy lasts to the horizon.
- Reconsider pending work after an incident arrival, completed trip or external event. When a closure affects the untraveled part of an active route, a team goes offline or capacity cannot cover its reservations, interrupt affected work, release its reservation and requeue the incident. On interruption keep the last reached road node. If a capacity drop requires preemption, interrupt the newest reservation first, with IDs breaking ties. Already admitted demand remains occupied.
- Keep the first team arrival as `first_response_minute`, even when a later interruption causes a retry or the incident remains unserved. Derive response delay from first contact and aggregate delays over served incidents. `reached_minute` records the completed trip's arrival at the incident.

## Roads and policy

- Use NetworkX shortest paths with positive integer travel minutes over available directed edges. Rebuild the cached graph on changes to open edges. For parallel open edges select the lowest weight, then lexicographically lowest edge ID. Canonical graph insertion order ensures repeatable shortest-path ties.
- Check capability, availability, care-level match, unreserved capacity, both route legs and completion by the horizon. Prefer the shortest team-to-incident route, then shortest onward route, then team and facility ID. A team can hold one active trip. Reserve demand before considering the next incident.
- Keep each incident visible with its served or unserved status. Record explicit reasons for capability, availability, facility capacity, reachability or horizon failures. Do not model clinical triage, partial allocation, transport to multiple facilities or in-motion route recovery.

## Interfaces and acceptance

- CLI: `python -m disasterops.simulator run [scenario.json] --output-dir <new-directory>`. Omit the file to use Flood v1. The CLI prints a short JSON summary. A new export directory receives `scenario.json`, `manifest.json`, `results.json` and `results.csv`. Existing directory contents are left intact.
- Use the same Scenario schema as the catalogue. The manifest records scenario ID, canonical payload hash, seed, horizon and baseline/version. Results record incident outcomes, route edge IDs, assignment/arrival/completion minutes, reasons and the event timeline. CSV has one row per incident. Keep elapsed wall-clock benchmark data out of deterministic artifacts.
- Compare repeated Flood v1 exports byte-for-byte. Hand-check directed reachability, closed/parallel roads, priority and ties, active-trip interruption, reservation limits, unavailable or busy teams, and completion at the horizon. Verify that failed validation and a destination collision preserve existing artifacts.
- Phase 2 should reuse the route and eligibility rules. Treat the benchmark cohort, optimization objective and live-agent tests as separate decisions.
