# Phase 2 optimization architecture

## Scope and shared simulator state

The optimizer is a local planning policy selected with `run --strategy ortools` or evaluated alongside nearest reachable with `compare`. Both runs independently replay the same scenario v1 and seed through the Phase 1 clock. They use the same directed road graph, event ordering, route options, capacity accounting and interruption rules. There is no database write, network call or change to the scenario schema.

```mermaid
flowchart LR
    E[Simulation clock and current state] --> P[Shared eligible routes]
    P --> N[Nearest reachable]
    P --> O[OR-Tools CP-SAT]
    O --> A[Independent batch validator]
    A -->|Valid solution| R[One-way dead-end check]
    A -->|Rejected or no incumbent| N
    R --> V[Validate any revised batch]
    V -->|Valid batch| E
    V -->|Rejected or no incumbent| N
    N --> E
    E --> X[Event trace and comparison exports]
```

## Model and objective

For each pending incident with feasible route legs, CP-SAT selects up to one approach team and one destination facility, or leaves it unassigned. Individual legs are binary selections tied to a served decision. Per-team constraints permit one new assignment per batch. Per-facility constraints sum demand from the entire batch against its remaining capacity, including active reservations and occupied units. A coupled constraint checks that both selected legs fit in the available simulated time. The options include only currently open directed routes, available capable teams and suitable facilities.

The integer objective first maximizes synthetic urgency-weighted demand (critical 3, urgent 2, routine 1), then minimizes the sum of planned response delays for selected incidents. The final term prefers lower stable option ranks. Canonical ordering, one worker and the scenario seed stabilize ties. The solver uses the current state and pending queue at each planning tick.

### One-way dead-end repair

[The repair](../disasterops/simulator/dead_end.py) checks whether a selected facility has no open directed route to an eligible, unselected incident whose only currently eligible team is the selected one. It looks for a feasible two-trip continuation. First it tries another destination for the first incident, then it tries serving the stranded incident first. Both trips must fit the remaining horizon and capacity, including the other assignments in the batch. The engine can revise one trip per batch and independently revalidates the revised batch before applying it.

Only the first trip is assigned and reserved. A later tick plans the follow-up using the state then available. The repair uses the current road and resource state. Future events, longer sequences and cases with multiple currently eligible teams remain outside this check. Solver status describes the original CP-SAT batch. The repair can alter that batch's planned response delays to preserve a feasible second trip.

## Validation and failure handling

[The validator](../disasterops/simulator/candidate_validation.py) consumes proposed trips and the authoritative tick snapshot. It does not import OR-Tools or trust the optimizer's option list. It checks references, unique incidents and teams, availability, capability, facility care level and aggregate capacity. It checks both paths using known edge identities, current closures, direction, endpoints and recomputed travel times, then checks the horizon. The engine applies nothing from a rejected batch. A successful batch is applied to the same snapshot because simulation time does not advance during solving.

Each solve uses at most one wall-clock second and 0.25 deterministic-time units with a single worker. A 12,000-route-option cap bounds model construction. Accept independently validated optimal or feasible incumbents. Where no usable incumbent exists, record the solver status and use nearest reachable. An impossible planning snapshot is reported as `no_feasible_assignments` with domain reasons and requires no solve. An OR-Tools `INFEASIBLE` status is retained separately; the normal model allows all decisions to be zero. If an accepted trip completes in zero minutes, a new batch may be solved in the same tick for the newly released team.

The exported `optimizer_decision` events include solver status, eligible and accepted counts, validator issues, fallback reasons and any applied dead-end repair. A time-limited incumbent may vary with environment. Flood v1 replays are checked byte-for-byte on the pinned toolchain. See [CP-SAT solver statuses](https://developers.google.com/optimization/cp/cp_solver).

## Research interface

`compare [scenario.json] --output-dir <new-directory>` exports `comparison.json` and both complete runs. Verify the paired manifests share scenario hash, seed and horizon. Response-delay percentiles cover only served incidents, so compare unserved cases and capacity alongside latency. Keep measured wall-clock times separate from simulated times and deterministic artifacts. See [benchmark report](BENCHMARK_REPORT.md).
