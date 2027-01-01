# Phase 5 research package

The local `benchmark` command tests how directed road closures, hospital capacity changes and evidence-backed priority changes affect allocation in Flood v1. It uses the same engine, independent candidate validator and export code as the interactive simulator.

## Run and reproduce

```powershell
python -m disasterops.simulator benchmark --output-dir artifacts/flood-research-v1
python -m disasterops.simulator benchmark --variant combined --seed 42 --output-dir artifacts/flood-research-replay
```

The output directory must be new. Existing directories are preserved. A successful run writes `experiment.json` after all other artifacts. A directory without that manifest may contain partial results and can be kept for diagnosis. Repeat `--variant` and `--seed` to select published cases. Use `--timing` to collect elapsed timings in a separate CSV.

The default run needs no database, browser, model server or API keys. `--include-ollama` adds a fifth arm using the bounded loopback adapter and an `OLLAMA_MODEL` installed on the workstation. `OLLAMA_BASE_URL` defaults to `http://127.0.0.1:11434`. `OLLAMA_TIMEOUT_SECONDS` defaults to 30 and is bounded to 1–60 seconds per request. The default four arms ignore `LLM_MODE` and do not contact a provider. Ollama runs record accepted stages, fallback to base priorities and ticks that lacked supported advice.

Replay an archived agent run offline using the directory for one strategy, such as `runs/combined/42/ollama` inside an earlier experiment.

```powershell
python -m disasterops.simulator replay-agent artifacts/flood-live/runs/combined/42/ollama --output-dir artifacts/ollama-replay
```

The command checks input hashes and validates each saved priority against the reconstructed evidence and snapshot. It writes a new run only if incident outcomes, summary and non-advisory timeline reproduce. Replayed advisory entries are marked `archive` and provider attempts remain in the original trace. Use the same solver environment when reproducing an archive.

## Frozen cohort

`flood-research-v1` pins canonical SHA-256 digests of the packaged Flood v1 scenario and its observation sidecar. A change to either base fixture requires a new experiment version. The published seeds are `42` through `51`, inclusive. Seeds are passed to the planner. The seed sweep keeps arrivals, incidents, initial resources and graph fixed within each variant.

| CLI variant | Disruptions | Observation evidence |
| --- | --- | --- |
| `normal` | No timed resource or road changes | Flood observations excluding the conflicting `obs-03` |
| `road-closure` | Both directed bridge closures and reopenings | Same as `normal` |
| `capacity-drop` | East hospital capacity reduction | Same as `normal` |
| `combined` | Bridge closures, capacity drop and team availability changes | Full Flood sidecar, including conflicting reports for `incident-08` |

Every case shares one scenario hash and evidence hash across its arms. The nearest-reachable and OR-Tools baselines use scenario urgency. The rules and fixture arms consume the same observations and use the same optimizer settings as the OR-Tools baseline. Rules normalize fresh, consistent evidence deterministically. The fixture arm exercises the agent graph and structured response validation with the same supported choices. The optional Ollama arm asks a local model to select among those choices. Synthetic scenario fields provide the evaluator's resource and demand records. Evidence influences priority through the existing validation rules.

## Evaluation

- Eligible demand includes all incident demand in the frozen scenario horizon. Served share divides completed demand by that amount. Unserved counts and reason codes are also published.
- Response delay is first contact minus arrival for served incidents only. The p90 uses nearest rank. The HTML report pools response samples and includes their count. Paired differences are computed within each seed before aggregation.
- Team utilization sums time assigned to trips, including interrupted trips, and divides it by available team time over the simulation. This includes the approach and onward travel. The auditor checks scheduled updates and arrivals, reconstructs resource and road state, and rechecks each applied assignment with the independent validator. It checks first contact, completion and interruption times and reconciles the incident outcomes and summary with the timeline. Invalid candidates rejected before application are counted separately.
- Advice evidence metrics count unique validated evidence IDs per run and effective priority changes per tick. Source IDs, original urgency and accepted urgency are exported. Conflicts, invalid advice and fallback reasons remain in the audit trail. There is no external rating of explanation quality in this cohort.
- Changed assignments compare final incident status, team, facility, dispatch minute and routes. The full timeline records intermediate assignments and interruptions. Comparisons include OR-Tools against nearest-reachable, each evidence arm against OR-Tools and fixture or Ollama against rules normalization.
- `--timing` measures simulation elapsed time, solver call duration and actual provider request duration as separate rows in seconds. Provider timings are end-to-end local client durations. Simulation elapsed time includes its work on solver and provider calls. Simulated arrival and response minutes come from the event clock.

Each `runs/<variant>/<seed>/<arm>/` directory contains the scenario, run manifest, one CSV row per incident and a structured decision timeline. Case-level `observations.json` records the common evidence. The root manifest records seeds, input and simulator source fingerprints, dependency versions, prompt and advice-schema provenance, solver settings and effective stage models. The traces retain validated advice and per-stage statuses, which can be inspected from the saved run even if a live model later returns a different answer.

This experiment uses one synthetic graph and fixed disruption inputs. The combined variant changes disruptions and evidence together, so its results do not isolate the effect of each change. Fixture agreement with rules demonstrates repeatability under the same evidence policy. It does not establish live-model or real-world improvement. See the [benchmark report](BENCHMARK_REPORT.md) for measured results.
