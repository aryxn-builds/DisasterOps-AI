# DisasterOps AI Simulator

DisasterOps AI is a local-first multi-agent research simulator. It will compare disaster resource allocation strategies against the same seeded incidents, road network, disruptions and resource constraints. The offline catalogue, validator and Phase 1 nearest-reachable baseline are implemented.

## Run the simulator

Use Python 3.11 or newer. From the repository root in PowerShell:

```powershell
python -m pip install -r requirements.txt
python -m disasterops.simulator list
python -m disasterops.simulator validate
python -m disasterops.simulator validate path/to/scenario.json
python -m disasterops.simulator schema
python -m disasterops.simulator run --output-dir artifacts/flood-v1
python server.py
```

Open `http://127.0.0.1:8000` to inspect Flood v1, view the schema and open the validation API. Run simulations through the CLI. After dependency installation the simulator operates offline, using local JSON and no database or model credentials.

Flood v1 has 20 incidents, 4 teams, 3 facilities, 9 nodes, 19 directed edges and 7 timed events. A run creates `scenario.json`, `manifest.json`, `results.json` and `results.csv` in a new output directory. Pass a custom scenario file after `run` to test different inputs. See [Roadmap](docs/ROADMAP.md) for the solver, agents and browser workspace.

## For developers

Start with [AGENTS.md](AGENTS.md), [Agent handover](agent.md) and the [documentation index](docs/README.md). See [Testing strategy](TESTING_STRATEGY.md) for checks and [Benchmark report](docs/BENCHMARK_REPORT.md) for actual measurements and pending research results.

[Historical SOS prototype](docs/legacy/README.md) points to the archived branch and its original setup.
