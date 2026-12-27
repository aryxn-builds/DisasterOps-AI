# Simulator glossary

| Term | Meaning |
| --- | --- |
| Scenario | Versioned synthetic input with incidents, roads, teams, facilities, timed disruptions and a seed. |
| Seed | A reproducible pseudorandom input. Phase 0 stores it; the engine will use it. |
| Horizon | Maximum simulated minute included in the experiment. |
| Node and directed edge | Synthetic graph position and a one-way travel link with a time cost. |
| Strategy | A planning policy evaluated with the same incident events and hard constraints. |
| Candidate | A proposed allocation that requires deterministic validation before it changes simulated state. |
| Manifest | Run metadata that identifies inputs, code, provider, policy, seed and outcomes for replay. |
| Fixture agent | Deterministic synthetic agent output for verification and demos. Distinguish it from a live model result. |
| Unserved | Eligible demand without a valid allocation within the modeled horizon. |

See [Data schema](DATA_SCHEMA.md) for contracts and [Benchmark report](BENCHMARK_REPORT.md) for the metric definitions.
