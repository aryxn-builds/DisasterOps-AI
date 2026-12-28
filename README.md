# DisasterOps AI Simulator

DisasterOps AI is a local-first multi-agent research simulator with an offline scenario catalogue, a nearest-reachable baseline, an independently validated OR-Tools optimizer and optional evidence-backed agent assistance.

## Run the simulator

Use Python 3.11 or newer. From the repository root in PowerShell:

```powershell
python -m pip install -r requirements.txt
python -m disasterops.simulator list
python -m disasterops.simulator validate
python -m disasterops.simulator validate path/to/scenario.json
python -m disasterops.simulator schema
python -m disasterops.simulator run --output-dir artifacts/flood-v1
python -m disasterops.simulator compare --output-dir artifacts/flood-v1-phase2
python -m disasterops.simulator compare --include-agent --output-dir artifacts/flood-v1-phase3
python server.py
```

Open `http://127.0.0.1:8000` to inspect Flood v1, view the schema and open the validation API. Run simulations through the CLI. After dependency installation the simulator operates offline, using local JSON and no database or model credentials.

Flood v1 has 20 incidents, 4 teams, 3 facilities, 9 nodes, 19 directed edges and 7 timed events. A run creates `scenario.json`, `manifest.json`, `results.json` and `results.csv` in a new output directory. Use `run --strategy ortools` for optimizer-only execution. `compare` generates both runs and a `comparison.json` summary on the same inputs. Pass a custom scenario file after either command to test different inputs. See [Phase 2 architecture](docs/PHASE_2_ARCHITECTURE.md) and [Roadmap](docs/ROADMAP.md).

Use `--include-agent` to add the offline agent fixture strategy, or `run --strategy agent-assisted` to run it on its own. The bundled Flood v1 scenario comes with synthetic observations. Supply `--observations path/to/observations.json` with a custom scenario to test your own evidence. See the [observation contract](docs/DATA_SCHEMA.md#phase-3-observations-and-agent-trace) and [provider settings](docs/AI_ARCHITECTURE.md#provider-modes-and-fallback).

## For developers

Start with [AGENTS.md](AGENTS.md), [Agent handover](agent.md) and the [documentation index](docs/README.md). See [Testing strategy](TESTING_STRATEGY.md) for checks and [Benchmark report](docs/BENCHMARK_REPORT.md) for actual measurements and pending research results.

[Historical SOS prototype](docs/legacy/README.md) points to the archived branch and its original setup.
