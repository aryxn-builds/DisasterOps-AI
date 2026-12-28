# Simulator benchmark report

## Phase 4 workbench verification

The Next.js production build, TypeScript check and full Python suite passed. The suite ran 60 tests, including three browser-run API regressions and four Chromium checks. Flood v1 results in the workbench matched CLI fixture behavior. The browser checks covered scenario validation, timed event editing, directed closures in replay, decision evidence, CSV export, and history after reload. The populated results table scrolled within its own region at 320 px. Keyboard landmark and screen navigation were checked at 320 and 768 px. This verifies the interactive workflow. The paired research cohort remains a Phase 5 deliverable.

### Pre-Phase 5 recheck

After fixing the seven workbench audit findings, all 65 tests passed. The Next.js production build, TypeScript check and Ruff checks passed. An unchanged Flood v1 clone retained all six synthetic observations, three priority changes and a 13-minute median response in fixture mode. Chrome and Edge at 390 px each matched all 12 scenario, manifest, result and CSV downloads against their browser run responses. Both reopened the recorded timeline after reload without a new run and showed the minute 37 interruption for Incident 08. The nine Phase 2 CLI files matched the historical baseline, and the 14 three-strategy CLI files replayed byte-for-byte.

The combined Phase 3 and Phase 4 suite passed 99 tests after applying the workbench to the base containing PR #2. The Next.js build and TypeScript check passed. All Phase 2, Phase 3 fixture, and Phase 3 rules CLI exports matched the published Phase 3 baseline byte-for-byte.

## Phase 3 PR hardening recheck

Compared the original PR head `f3bffe7` with revision 2 on the bundled Flood v1 scenario, seed 42, using Python 3.14.4. All cohorts served 15 of 20 incidents and 29 of 37 demand units.

| Strategy | Median / p90 before | Median / p90 after |
| --- | ---: | ---: |
| Nearest reachable | 14 / 63 min | 14 / 63 min |
| OR-Tools | 14 / 28 min | 14 / 28 min |
| Agent-assisted fixture | 13 / 28 min | 13 / 28 min |
| Matched rules-only policy | — | 13 / 28 min |

The fixture and rules cohorts used byte-identical observation inputs, logged six accepted stages each and made zero live calls. Rules and fixtures endorsed the same validated priorities in this case. This shows the effect of the evidence policy on this synthetic scenario. Live LLM contribution remains unmeasured.

Ran `python -m disasterops.simulator compare --include-agent` twice per offline mode in fresh directories. All 14 files replayed byte-for-byte within each cohort. All nine Phase 2 files matched both the pre-fix run and earlier Phase 2 artifacts. The only changed fixture files against the original PR are `comparison.json`, `agent-assisted/manifest.json` and `agent-assisted/results.json`. They carry the new budget metadata, agent version and snapshot fingerprints. Scenario, observation and incident CSV files retained their bytes.

The original 53 tests passed on the PR head. The hardened suite passed 87 tests, with Ruff, compileall and pip check passing locally. Provider tests used HTTP mocks.

## Phase 3 fixture comparison

Ran `python -m disasterops.simulator compare --include-agent --output-dir artifacts/flood-v1-phase3` on Flood v1, seed 42, using the bundled observation sidecar. All three runs served 15 of 20 incidents and 29 of 37 demand units. Median first-response delay was 14 minutes for nearest reachable, 14 for OR-Tools and 13 for agent-assisted fixture. P90 was 63, 28 and 28 minutes, respectively. Six advisory stages accepted fixture output and three ticks used raised planning priorities. The agent-assisted optimizer recorded zero rejected batches and fallbacks. The automated replay matched all 14 files byte-for-byte.

The active suite passed 53 tests. Provider timeout, quota, failover and request envelopes were covered using mocks. No live model measurements were taken. These results measure one fixture strategy under the supplied synthetic observations.

## Phase 1 and 2 recheck

Ran `python -m disasterops.simulator compare --output-dir artifacts/flood-v1-phase2-recheck` with baseline and optimizer revision 2. Flood v1 still serves 15 of 20 incidents and 29 of 37 demand units in both strategies. Served median response is 14 minutes for both, with p90 of 63 for nearest reachable and 28 for OR-Tools. The optimizer reported 15 optimal batches, 19 ticks with no feasible assignment, and zero fallbacks, rejected batches or repairs. The automated replay matched all nine files byte-for-byte.

The active suite passed 35 tests. The post-contact interruption reproducer records first contact at minute 2 and the successful retry at minute 3 in both modes. Duplicate properties fail on CLI and HTTP. The one-way reproducer now serves both incidents, up from one with the original optimizer. The tests also verify an alternate destination, capacity shared by the two trips and a horizon that prevents the repair.

A separate trace replay checked 575 assignment starts across 32 Flood variants and both policies. It verified directed routes, closures, capability, availability, facility reservations, horizon, first contact and served-only metrics. Eight variant pairs replayed identically. Variants use Python `Random` seeds 0–31, ±4 minute shifts of incident and event times, incident demands 1–4, initial facility capacities 0–10 and five removed directed edges for seeds 16–31. Served demand matched in 29 variants. OR-Tools served more in seeds 28 and 30, and nearest reachable served more in seed 7 (23 vs 22 units). This checks correctness and illustrates variation in coverage. The paired research cohort is a later phase.

## Measured in Phase 2

Executed `python -m disasterops.simulator compare --output-dir artifacts/flood-v1-phase2`. Both strategies used Flood v1, seed 42, the same input hash and a 120-minute horizon. The exported Phase 1 baseline files also matched the earlier Phase 1 run byte-for-byte.

| Metric | Nearest reachable | OR-Tools |
| --- | ---: | ---: |
| Incidents served / total | 15 / 20 | 15 / 20 |
| Demand served / eligible units | 29 / 37 | 29 / 37 |
| Unserved incidents due to capacity | 5 | 5 |
| Simulated response delay, median / p90 among served | 14 / 63 minutes | 14 / 28 minutes |
| Interrupted assignments | 2 | 2 |
| Engine-only wall time, median / p95 | 3.603 / 4.854 ms | 47.723 / 70.899 ms |

The optimizer logged 15 optimal batches, 19 ticks with no feasible assignment, zero rejected batches and zero fallbacks. On this scenario, it served the same demand and reduced p90 delay by 35 simulated minutes. This comparison is one synthetic scenario and seed. A broader cohort and live-agent results remain reserved for their respective phases.

The timing run used Python 3.14.4, NetworkX 3.6.1 and OR-Tools 9.15.6755 on Windows AMD64. It measured `run_simulation` after fixture load, with 5 warm-ups and 30 timed runs per strategy and nearest-rank p95. It excludes HTTP and file exports. The active test suite passed 24 cases, including paired byte-for-byte replay, a known small optimum, capacity limits, tampered paths and timeout fallback.

## Measured in Phase 1

Flood v1, schema 1, seed 42, 120-minute horizon; nearest-reachable baseline v1. One run produced the following synthetic outcomes:

| Metric | Result |
| --- | ---: |
| Incidents served / total | 15 / 20 |
| Demand served / eligible units | 29 / 37 |
| Unserved incidents | 5, all facility capacity |
| Simulated response delay, median / p90 among served | 14 / 63 minutes |
| Interrupted assignments | 2 |

Run `python -m disasterops.simulator run --output-dir artifacts/flood-v1` with a new destination. The artifacts are reproducible; the automated regression compares all four files byte-for-byte. The active suite passed 16 tests, including directed/parallel routes, event order, closures, team availability, capacity reduction, validation and existing-directory protection.

Engine-only local timing on Python 3.14.4, NetworkX 3.6.1 and Windows AMD64: **1.98 ms median, 2.56 ms p95**, measured over 100 runs after 20 warm-ups with the fixture already loaded. Timing excludes file loading, exports and HTTP. This is a single-scenario baseline; OR-Tools and live-agent comparisons are pending.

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
| Response delay | First simulated team arrival minute minus incident arrival minute. Report median and p90 for served incidents with the unserved count separately. |
| Utilization | Assigned eligible team minutes divided by available simulated team minutes. |
| Feasibility | Count of rejected or invalid candidates and hard-constraint violations in accepted assignments, with solver outcomes and execution time. |
| Agent evidence | Supported references, rejected output, fallback frequency, and changes to planner inputs and resulting assignments. |

Benchmark the same versioned scenario and seed across nearest reachable, optimizer-only and agent-assisted modes. Track graph, constraint policy, software and solver versions alongside results. No simulated coverage, delay, optimizer or live model measurements have been produced in Phase 0.
