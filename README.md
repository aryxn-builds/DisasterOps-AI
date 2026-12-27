# DisasterOps AI Simulator

DisasterOps AI is a local-first multi-agent research simulator. The project will compare disaster resource allocation strategies against the same seeded incidents, road network, disruptions and resource constraints. Phase 0 delivers the offline scenario catalogue and validator.

## Run Phase 0

Use Python 3.11 or newer. From the repository root in PowerShell:

```powershell
python -m pip install -r requirements.txt
python -m disasterops.simulator list
python -m disasterops.simulator validate
python -m disasterops.simulator validate path/to/scenario.json
python -m disasterops.simulator schema
python server.py
```

Open `http://127.0.0.1:8000` to inspect the bundled Flood v1 fixture, view the schema and open the validation API. The simulator entry point binds to loopback. After dependency installation, Phase 0 operates offline using local JSON. It needs no database configuration or model credentials.

The reference fixture has 20 incidents, 4 teams, 3 facilities, 9 nodes, 19 directed edges and 7 timed events. The event clock, routing, solver and agent run modes belong to later phases. See [Roadmap](docs/ROADMAP.md) for status and acceptance criteria.

## For developers

Start with [AGENTS.md](AGENTS.md), [Agent handover](agent.md) and the [documentation index](docs/README.md). See [Testing strategy](TESTING_STRATEGY.md) for checks and [Benchmark report](docs/BENCHMARK_REPORT.md) for actual measurements and pending research results.

[Historical SOS prototype](docs/legacy/README.md) points to the archived branch and its original setup.
