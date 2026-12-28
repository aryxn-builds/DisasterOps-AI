# Simulator testing strategy

## Phase 0 checks

From the repository root:

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -q tests/test_simulator.py
python -m disasterops.simulator validate
python -m disasterops.simulator schema
python -m ruff check disasterops/simulator tests/test_simulator.py server.py
```

The simulator tests exercise default startup with deliberately invalid database configuration, fixture discovery, the generated schema, strict type handling, bad references, duplicate IDs, horizon bounds, malformed and oversized inputs, redaction, CLI errors and absence of legacy routes. Duplicate JSON property regressions cover root and nested keys, escaped key spellings, redacted unknown keys and rejection before export. The Phase 0 Chromium smoke check confirmed keyboard navigation, no horizontal overflow at 320 px and local-only resources. Start `python server.py` for a loopback smoke check. Results and measured input validation costs belong in the [Benchmark report](docs/BENCHMARK_REPORT.md).

Run `python -m pytest -q` to exercise the complete active simulator suite. Historical SOS tests are available through the [Git archive](docs/legacy/README.md).

## Phase 1 checks

```powershell
python -m pytest -q tests/test_simulation_engine.py
python -m disasterops.simulator run --output-dir artifacts/flood-v1
```

The engine suite exercises both graph directions, parallel edges, priority, known route times, zero-minute trips, horizon completion, interruption and capacity release. It verifies that first contact survives a retry or an eventual unserved outcome and that served-only statistics still exclude unserved outcomes. It verifies that Flood v1 exports reproduce byte-for-byte and that invalid scenarios and existing output directories are handled safely.

## Phase 2 checks

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -q tests/test_simulation_engine.py
python -m disasterops.simulator compare --output-dir artifacts/flood-v1-phase2
```

Check that a known small case reaches its optimum, reservations stay within aggregate capacity, corrupted or conflicting batches are rejected, and a forced solver timeout uses the recorded fallback. One-way regression cases exercise visit reordering, an alternate facility, shared facility capacity and insufficient time for both trips. Compare both Flood v1 runs and replay all artifacts byte-for-byte. Keep one-scenario timing evidence separate from the research cohort. [Benchmark report](docs/BENCHMARK_REPORT.md)

## Phase 3 checks

```powershell
python -m pytest -q tests/test_agents.py
python -m disasterops.simulator run --strategy agent-assisted --output-dir artifacts/flood-v1-agent-assisted
python -m disasterops.simulator compare --include-agent --output-dir artifacts/flood-v1-phase3
```

Verify there are three results directories and that the comparison and all 13 run files replay byte-for-byte in fixture mode. The tests check that a bounded priority changes an allocation while safety constraints still apply, absent or conflicting evidence cannot raise priorities, and stale snapshots, invented IDs, malformed JSON, quota, timeout and missing configuration fall back. Wire tests use mocked HTTP responses. Keep live smoke measurements separate and use an explicitly authorized provider.

`tests/test_agent_hardening.py` covers direct evidence validation, malformed credentials, secret-bearing metadata, independent concurrent budgets, cross-stage replies and bounded gzip. Run paired `LLM_MODE=fixture` and `LLM_MODE=rules` comparisons with the same observations and fresh output directories. The read-only GitHub Actions workflow runs pytest, Ruff, compileall and pip check on Python 3.11 and 3.14 with hosted providers disabled.

## Phase 4 checks

```powershell
$env:NEXT_TELEMETRY_DISABLED = '1'
npm --prefix frontend ci
npm --prefix frontend run build
npm --prefix frontend run typecheck
python -m pip install -r requirements-dev.txt
python -m playwright install chromium
python -m pytest -q
```

`tests/test_browser_runs.py` checks the local API, duplicate properties, bounds, foreign origins, deterministic results and fixture-only behavior. `tests/test_workbench_browser.py` starts a disposable loopback server and drives the built UI with Chromium. It covers import errors, timed road and capacity variants, comparison, closure replay, evidence trace, CSV download, persistence across reload, failed runs and keyboard navigation at 320 and 768 px. Build the frontend before running the Chromium tests. The workbench has no external asset requests in the tested flow.

The pre-Phase 5 regressions check new and legacy Flood variants with inherited evidence, saving an open timed event edit, disabling assistance after an invalid upload, strict UTF-8 imports, reopening a saved replay without a run request, clearing interrupted routes and rendering parallel closed and open paths separately.

The workbench CI job builds and type-checks the static frontend and runs the local run API and browser suites with Chromium. See the [Simulator CI workflow](.github/workflows/simulator-ci.yml).

## Later phases

Check reproducible event ordering, directed routes, blocked roads, unavailable teams, capacity, infeasibility and independently validated solver output. Test agent IDs, stale inputs, missing provider settings, fabricated output, timeout and fallback. Use paired seeds, identical hard constraints and versioned inputs. Test high-level Scenarios–Run–Results browser flows when the React UI exists. Hosted checks cover private access, bounded work, quota/cold-start behavior and recovery.
