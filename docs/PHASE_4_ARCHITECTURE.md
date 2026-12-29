# Phase 4 workbench architecture

```mermaid
flowchart LR
    A[Next.js static workbench] --> B[FastAPI loopback endpoints]
    A --> C[IndexedDB versions and run history]
    B --> D[Scenario and observation validators]
    D --> E[Simulation engine and selected strategies]
    E --> F[Run results and recorded trace]
    F --> A
    A --> G[Canvas replay, comparison and downloads]
```

The TypeScript workbench is built in `frontend/out`. The Python server serves the build on the same origin as the API. The original inspection page is available before a frontend build. No application database or model credentials are needed. Production bundles and browser dependencies are ignored by Git. The lockfile makes the frontend install reproducible.

**Scenarios.** Load bundled JSON or decode an imported file as strict UTF-8 before passing it to the scenario validator. Clone or import to create a saved version. Save includes a pending new or edited timed event for roads, facility capacity or team availability. An invalid pending event must be corrected or discarded. Clone copies the parent's observation evidence and binds it to the new scenario ID. The save validates inherited observation minutes and lets the user correct the draft or explicitly omit the incompatible records from the new version. IndexedDB stores its companion evidence independently from the parent.

**Run.** Select one or more strategies and a seed and horizon. A valid custom sidecar overrides scenario evidence. An invalid upload only blocks requests that include agent assistance. Scenario evidence can be disabled in Advanced. The API validates all supplied evidence against the run snapshot. Replay uses recorded state to distinguish interrupted trips from current assignments and draws parallel roads in separate lanes.

**Results.** IndexedDB retains completed results and failed attempts on this browser origin. **Replay run** uses the selected strategy and stored bundle, including after reload. Comparison uses matched inputs. The accessible comparison table accompanies the Chart.js demand chart. Decision trace exposes evidence IDs and priorities, and downloads use the same definitions as the CLI.

The run endpoint accepts one batch at a time and checks a shared 20-second deadline at simulation ticks and solver batches. A timed-out browser run returns an explicit failure. Browser assistance is pinned to fixture mode. CLI configuration controls optional local or hosted providers. Hosted storage, browser authentication and remotely running simulations belong to Phase 6.

See [user flow](USER_FLOW.md), [API contracts](API_CONTRACTS.md), [security](SECURITY.md) and [testing strategy](../TESTING_STRATEGY.md).
