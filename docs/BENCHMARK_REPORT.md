# Simulator benchmark report

## Measured in Phase 0

Environment: Python 3.14.4, Windows AMD64. Fixture: bundled `flood-v1` schema v1, seed 42, 7,287 bytes in the measured checkout, 9 nodes, 19 edges, 20 incidents, 4 teams, 3 facilities and 7 disruption events.

The benchmark warms each operation 100 times and times 1,000 iterations with `perf_counter_ns`. Median and nearest-rank p95 are in microseconds. This is a single local input-validation run. It measures neither HTTP latency nor simulated response time.

| Operation | Median | p95 |
| --- | ---: | ---: |
| Parse and validate resident JSON, then summarize | 127.9 µs | 137.4 µs |
| Open and read local fixture, parse and validate, then summarize | 259.6 µs | 304.9 µs |
| Reject one invalid edge reference and construct field errors | 128.5 µs | 137.1 µs |

Executed verification also covered a real loopback startup with an invalid database URL. The home page and catalogue loaded, and the former auth route returned 404. The combined simulator and legacy SQLite API/Chromium suite passed 16 cases with one PostgreSQL-only concurrency check skipped. A separate legacy PostgreSQL attempt started its isolated database but could not import Alembic from the sandbox-restricted dependency directory. In that attempt all four simulator tests passed and the 13 legacy cases stopped during setup.

## Reproduce

Run this from the repository root in PowerShell:

```powershell
@'
import json
from math import ceil
from statistics import median
from time import perf_counter_ns

from pydantic import ValidationError
from disasterops.simulator.scenarios import BUNDLED_SCENARIOS, load_scenario, validation_issues
from disasterops.simulator.schema import Scenario, ScenarioSummary

path = BUNDLED_SCENARIOS["flood-v1"]
valid = path.read_bytes()
invalid = json.loads(valid)
invalid["events"][0]["edge_id"] = "missing-edge"
invalid = json.dumps(invalid).encode()

def reject_reference():
    try:
        Scenario.model_validate_json(invalid)
    except ValidationError as error:
        return validation_issues(error)
    raise AssertionError("Invalid fixture unexpectedly passed")

for label, check in (
    ("In-memory validation + summary", lambda: ScenarioSummary.from_scenario(Scenario.model_validate_json(valid))),
    ("File read + validation + summary", lambda: ScenarioSummary.from_scenario(load_scenario(path))),
    ("Invalid reference + error extraction", reject_reference),
):
    for _ in range(100):
        check()
    samples = []
    for _ in range(1000):
        start = perf_counter_ns()
        check()
        samples.append((perf_counter_ns() - start) / 1000)
    samples.sort()
    print(f"{label}: median {median(samples):.1f} us, p95 {samples[ceil(.95 * len(samples)) - 1]:.1f} us")
'@ | python -
```

## Published research metrics for later phases

| Metric | Definition |
| --- | --- |
| Served demand | Served eligible demand units divided by total eligible demand units. Publish numerator and denominator and report zero eligible demand as unavailable. |
| Unserved incidents | Eligible incidents that did not receive a qualifying service outcome by the horizon, grouped by reason. |
| Response delay | Simulated arrival minute minus incident arrival minute. Report median and p90 for served incidents with the unserved count separately. |
| Utilization | Assigned eligible team minutes divided by available simulated team minutes. |
| Feasibility | Count of rejected or invalid candidates and hard-constraint violations in accepted assignments, with solver outcomes and execution time. |
| Agent evidence | Supported references, rejected output, fallback frequency, and changes to planner inputs and resulting assignments. |

Benchmark the same versioned scenario and seed across nearest reachable, optimizer-only and agent-assisted modes. Track graph, constraint policy, software and solver versions alongside results. No simulated coverage, delay, optimizer or live model measurements have been produced in Phase 0.
