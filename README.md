# DisasterOps AI Simulator

DisasterOps AI is a local-first research simulator for synthetic disaster scenarios. The workbench lets you edit scenario versions, replay simulations and compare nearest reachable, OR-Tools and agent-assisted fixture runs.

## Run the simulator

Use Python 3.11 or newer. From the repository root in PowerShell:

```powershell
python -m pip install -r requirements.txt
$env:NEXT_TELEMETRY_DISABLED = '1'
npm --prefix frontend ci
npm --prefix frontend run build
python server.py
```

Open [the local workbench](http://127.0.0.1:8000). The build needs Node.js 20.9 or newer. FastAPI serves the static frontend and local APIs from one address. Scenarios and run history are saved in your browser. The workbench runs offline after setup, and agent assistance uses synthetic fixtures. Restart the server after rebuilding the frontend.

The Python CLI remains available without building the browser UI:

```powershell
python -m disasterops.simulator list
python -m disasterops.simulator validate
python -m disasterops.simulator validate path/to/scenario.json
python -m disasterops.simulator schema
python -m disasterops.simulator run --output-dir artifacts/flood-v1
python -m disasterops.simulator compare --output-dir artifacts/flood-v1-phase2
python -m disasterops.simulator compare --include-agent --output-dir artifacts/flood-v1-phase3
```

Flood v1 has 20 incidents, 4 teams, 3 facilities, 9 nodes, 19 directed edges and 7 timed events. A run creates `scenario.json`, `manifest.json`, `results.json` and `results.csv` in a new output directory. Use `run --strategy ortools` for optimizer-only execution. `compare` generates both runs and a `comparison.json` summary on the same inputs. Pass a custom scenario file after either command to test different inputs. See [Phase 2 architecture](docs/PHASE_2_ARCHITECTURE.md) and [Roadmap](docs/ROADMAP.md).

Use `--include-agent` to add the offline agent fixture strategy, or `run --strategy agent-assisted` to run it on its own. The bundled Flood v1 scenario comes with synthetic observations. Supply `--observations path/to/observations.json` with a custom scenario to test your own evidence. See the [observation contract](docs/DATA_SCHEMA.md#phase-3-observations-and-agent-trace) and [provider settings](docs/AI_ARCHITECTURE.md#provider-modes-and-fallback).

## Run a research benchmark

```powershell
python -m disasterops.simulator benchmark --output-dir artifacts/flood-research-v1
```

Open `report.html` in the new output directory to compare four Flood variants on ten paired seeds. The directory also contains per-run JSON and CSV exports, coverage and response metrics, paired differences and failure cases. Use `--variant combined --seed 42` for a single matched case. The default run is offline and needs no keys. See the [research package](docs/PHASE_5_ARCHITECTURE.md).

Use `replay-agent <archived-run-directory> --output-dir <new-directory>` to reproduce saved agent allocation decisions without calling a model. For an optional local Ollama arm, configure the installed model and run `benchmark --include-ollama`. [Provider settings](docs/AI_ARCHITECTURE.md#provider-modes-and-fallback).

## Hosted accounts

The hosted app provides an introduction, verified email accounts and a private workspace for each user. Open **Quick start guide** inside the workbench. Start with Flood v1, compare strategies and use **Download comparison PDF** on a completed result. The three-page PDF summarizes stored metrics with charts and requires no model API. See the [deployment guide](docs/DEPLOYMENT.md) for Vercel, Neon Auth, Gmail SMTP and release checks.

## For developers

Start with [AGENTS.md](AGENTS.md), [Agent handover](docs/agent.md) and the [documentation index](docs/README.md). See [Testing strategy](docs/TESTING_STRATEGY.md) for checks and [Benchmark report](docs/BENCHMARK_REPORT.md) for measured results.

[Historical SOS prototype](docs/legacy/README.md) points to the archived branch and its original setup.
