# Architecture

## Implemented Phase 0

```mermaid
flowchart LR
    CLI[Offline CLI] --> Schema[Scenario v1 validator]
    Web[Loopback workbench and API] --> Schema
    Fixture[Bundled synthetic JSON] --> Schema
    Schema --> Evidence[Summary or field-level issues]
```

[server.py](../server.py) boots the FastAPI simulator independently of the legacy backend. The CLI and API share Pydantic contracts and the bundled file loader. The API serves a static workbench and read-only catalogue, along with a non-persisting validation operation. Unknown IDs return 404. Imports do not trigger database connections, outbound HTTP or agent calls.

## Implemented Phase 1

The `run` CLI validates a scenario and calls the [domain engine](../disasterops/simulator/engine.py). The engine owns the minute clock, resource state and nearest-reachable policy. [Routing](../disasterops/simulator/routing.py) caches shortest paths for a snapshot of open directed edges. [Exports](../disasterops/simulator/exports.py) writes scenario, manifest, results JSON and incident CSV into a new directory.

See [Phase 1 architecture](PHASE_1_ARCHITECTURE.md) for the engine design and export interface.

## Implemented Phase 2

The simulator uses [shared planning rules](../disasterops/simulator/planning.py) and a bounded [OR-Tools solver](../disasterops/simulator/optimizer.py). The engine [independently validates](../disasterops/simulator/candidate_validation.py) the solver batch and any [one-way dead-end repair](../disasterops/simulator/dead_end.py) before applying it. The CLI runs both strategies on a shared scenario with independent state and emits a paired comparison. See [Phase 2 architecture](PHASE_2_ARCHITECTURE.md).

## Implemented Phase 3

The CLI can run an [advisory graph](AI_ARCHITECTURE.md) between route eligibility and CP-SAT. It reads a synthetic observation sidecar and a frozen view of eligible options. Its validated output can adjust the solver's priority weights. Execution and independent feasibility validation remain in the engine.

## Implemented Phase 4

FastAPI serves a static Next.js export and a loopback-only simulation endpoint. The workbench handles scenario versions, replay, side-by-side results and downloads. It stores selected scenario versions and run history in the browser. See [Phase 4 architecture](PHASE_4_ARCHITECTURE.md).

## Implemented Phase 5

The [local benchmark runner](PHASE_5_ARCHITECTURE.md) uses the simulator engine and its existing run exports. It archives a frozen Flood cohort, rebuilds assignment state from the event trace for an independent audit, calculates paired metrics and writes an HTML report. Batch artifacts stay on the workstation. Default arms use offline rules and fixtures. The same bounded loopback provider adapter handles explicit Ollama experiments.

## Phase 6 private hosting

The hosted Next.js build uses Vercel Authentication with All Deployments protection and a same-origin server route. The route allowlists simulator paths and sends its private token to Render. A standalone FastAPI app verifies the token before serving data or running fixture strategies. Neon stores versions and comparisons over pooled verified TLS. The migration owner applies Alembic changes over a separate direct connection. Local builds serve the static workbench with IndexedDB. The hosted-mode stack is verified locally. Provider provisioning and live verification are pending. [Deployment](DEPLOYMENT.md).

The core optimizer and validation services must run without the agent graph. Keep benchmark batches local and separate from interactive work. See [Data schema](DATA_SCHEMA.md), [AI architecture](AI_ARCHITECTURE.md) and [System design](SYSTEM_DESIGN.md).
