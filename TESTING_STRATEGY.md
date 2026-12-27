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

The simulator tests exercise default startup with deliberately invalid database configuration, fixture discovery, the generated schema, strict type handling, bad references, duplicate IDs, horizon bounds, malformed and oversized inputs, redaction, CLI errors and absence of legacy routes. The Phase 0 Chromium smoke check confirmed keyboard navigation, no horizontal overflow at 320 px and local-only resources. Start `python server.py` for a loopback smoke check. Results and measured input validation costs belong in the [Benchmark report](docs/BENCHMARK_REPORT.md).

Run `python -m pytest -q` to exercise the complete active simulator suite. Historical SOS tests are available through the [Git archive](docs/legacy/README.md).

## Phase 1 checks

```powershell
python -m pytest -q tests/test_simulation_engine.py
python -m disasterops.simulator run --output-dir artifacts/flood-v1
```

The engine suite exercises both graph directions, parallel edges, priority, known route times, zero-minute trips, horizon completion, interruption and capacity release. It verifies that Flood v1 exports reproduce byte-for-byte and that invalid scenarios and existing output directories are handled safely.

## Later phases

Check reproducible event ordering, directed routes, blocked roads, unavailable teams, capacity, infeasibility and independently validated solver output. Test agent IDs, stale inputs, missing provider settings, fabricated output, timeout and fallback. Use paired seeds, identical hard constraints and versioned inputs. Test high-level Scenarios–Run–Results browser flows when the React UI exists. Hosted checks cover private access, bounded work, quota/cold-start behavior and recovery.
