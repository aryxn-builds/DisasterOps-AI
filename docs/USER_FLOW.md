# User flow

## Phase 0: inspect and validate

1. Start `python server.py` and open `http://127.0.0.1:8000`.
2. Choose **Open Flood v1** to see the synthetic fixture. Choose **View schema** for the JSON Schema or **OpenAPI contract** for the HTTP interface.
3. Copy the fixture to a new local file, edit it and run `python -m disasterops.simulator validate path/to/scenario.json`. The result is a summary or a field path and reason. The bundled file is untouched.
4. Use the CLI when running without a browser. `list` shows fixtures and `schema` prints the versioned contract.

## Phase 1: run and inspect a baseline

1. Run `python -m disasterops.simulator run --output-dir artifacts/flood-v1`.
2. Open `results.csv` for incident outcomes or `results.json` for the event timeline, interruptions and summary. Inspect `manifest.json` for reproducibility metadata.
3. Copy and vary the scenario to test another closure or resource change. Pass the file to `run` and select a new output directory. Existing runs stay intact.

## Phase 2: compare strategies

1. Run `python -m disasterops.simulator compare --output-dir artifacts/flood-v1-phase2`.
2. Open `comparison.json` for matched summaries, deltas and solver/fallback counts. The two subfolders retain the complete run artifacts.
3. Inspect `ortools/results.json` for per-tick solver and validator decisions. Use the matching manifests to verify both strategies ran on the same inputs. For an optimizer-only run use `run --strategy ortools` and a new output directory.

## Phase 3: compare with agent assistance

1. Run `python -m disasterops.simulator compare --include-agent --output-dir artifacts/flood-v1-phase3`. The bundled synthetic observations and fixture adapter work offline.
2. Open `comparison.json` for all three summaries and deltas. In `agent-assisted/results.json`, inspect evidence flags, effective planning priorities and provider stage outcomes. The agent run also exports its observation sidecar.
3. Supply `--observations` with a custom scenario to vary the evidence. Use `run --strategy agent-assisted` to run only the assisted strategy. See [provider settings](AI_ARCHITECTURE.md#provider-modes-and-fallback) for optional model experiments.

## Planned research workspace

| View | Actions | Output |
| --- | --- | --- |
| Scenarios | Open a fixture, clone, import/edit and validate. | Frozen versions and precise field errors. |
| Run | Choose strategies, seed and permitted agent mode. Run and replay events. | Timeline, graph, progress, affected incidents and failure states. |
| Results | Compare strategies, inspect decision trace and download exports. | Coverage, delay, unserved reasons, solver status and reproducible artifacts. |

Use a white/near-black interface with roughly 8% blue and 2% teal accents, 24 px desktop padding, 16 px mobile padding and 44 px primary targets. Expected keyboard navigation, focus restoration, text alternatives and real loading/error states are described in the [UI specification](SIMULATOR_ROADMAP.md). There is no citizen sign-up, OTP, GPS, messaging or SMS step in this workflow.
