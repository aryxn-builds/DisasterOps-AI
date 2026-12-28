# Data schema

## Implemented file and API contract

The source of truth is [schema.py](../disasterops/simulator/schema.py). Generate the machine-readable contract with `python -m disasterops.simulator schema` or fetch `GET /api/v1/sim/schema`.

| Record | Fields and semantics |
| --- | --- |
| Scenario | Version exactly 1, lowercase ID, short title, integer seed, 1–1440 minute horizon and six collections. |
| Node | Unique ID and display-only x/y integers in 0–100. |
| Edge | Unique ID, distinct known from/to nodes, positive travel minutes. Edges are directional. |
| Incident | ID, known node, arrival within horizon, positive demand, urgency, required team capability and facility care level. |
| Team | ID, known node, distinct capabilities and availability. |
| Facility | ID, known node, distinct care levels and capacity in synthetic demand units. |
| Event | Unique ID, minute within the horizon and a type-specific edge/team/facility reference. Road events set closure, team events set availability, and facility events set capacity. |

IDs are unique within each collection. Unknown references and duplicate IDs have field-specific errors. CLI and HTTP reject repeated JSON properties at any nesting level with `duplicate_key` before schema validation. Maxima are 200 nodes, 1,000 edges, 200 incidents, 100 teams, 100 facilities and 500 events. Every import has a raw 256 KiB limit. The seed and contents identify fixture inputs. Validation never reserves resources or creates run records.

## Implemented Phase 1 export contract

| File | Contents |
| --- | --- |
| `scenario.json` | Normalized input under scenario schema version 1. |
| `manifest.json` | Scenario ID, SHA-256 of canonical input JSON, seed, horizon, baseline strategy/version and routing dependency version. |
| `results.json` | Summary, one served or unserved outcome per incident, and chronological timeline. |
| `results.csv` | One row per incident. Missing numeric values are blank, and route edge IDs are pipe-separated. |

An outcome identifies its incident, arrival minute, urgency and demand. Served records include team, facility, assignment/reach/completion times and routes for the successful trip. Unserved records include a reason. Baseline revision 2 adds `first_response_minute` to JSON and CSV and calculates `response_delay_minutes` from that first contact. Both values can be present on an unserved record if a team reached the incident before an interruption. Median and p90 use only served records. Timeline events retain every contact and interrupted trip.

## Phase 2 comparison and solver metadata

The optimizer exports the same four run files. Its manifest adds `optimizer_version` and `solver` (version, worker count, budget, option cap and urgency weights). The trace records `optimizer_decision` with `status`, `eligible_incidents`, `accepted_assignments`, `fallback_reason` and `validation_issues`. Optimizer revision 2 adds `dead_end_repair`, which is null or identifies the team, stranded incident and the original and replacement incident and facility. An eligible incident omitted by the last valid batch can have reason `not_selected`.

`compare` writes both run directories, `nearest-reachable/` and `ortools/`, plus `comparison.json`. The summary contains scenario ID and seed, both strategy summaries, signed OR-Tools-minus-baseline deltas, solver status counts, and counts for fallback, rejected batches and applied `dead_end_repairs`. Missing delay deltas are null. Match both manifests' scenario hashes for paired analysis.

## Phase 3 observations and agent trace

A separate UTF-8 JSON file supplies up to 256 synthetic observations within 64 KiB. Use `--observations` when running a custom scenario with assistance. The bundled Flood v1 run uses [its packaged sidecar](../disasterops/simulator/fixtures/flood-v1-observations.json). With no observations, the advisor keeps the original priorities.

```json
{
  "schema_version": 1,
  "scenario_id": "flood-v1",
  "observations": [
    {"id": "obs-01", "incident_id": "incident-03", "minute": 5, "urgency": "urgent"}
  ]
}
```

Each ID is unique within the sidecar. An observation references an existing incident and a minute from its arrival through the scenario horizon. Urgency allows `routine`, `urgent`, `critical` or `null` for an unresolved report. Unknown fields and duplicate JSON properties are rejected.

The `agent-assisted` run adds normalized `observations.json` and an `agent` manifest object with graph version, configured mode and sanitized model IDs, evidence hash, call budget and actual live attempts. Its `agent_decision` timeline entries record snapshot ID, stale or conflicting evidence, route assessments, provider outcomes, budget usage and effective priorities with cited evidence IDs. Existing incident output fields carry the original scenario urgency. `compare --include-agent` adds the third run and its deltas against `ortools`, with separate agent stage and optimizer counts. The `requested_mode` field distinguishes fixture, rules and live-provider cohorts.

## Phase 4 browser storage

IndexedDB stores two collections by browser origin. `versions` contains the validated Scenario v1 value, local version key, timestamp, import or variant source, and an optional observation sidecar. Cloning copies evidence records and updates the sidecar's `scenario_id` to the new version. Recognizable legacy Flood variants recover the bundled evidence when their incident identities match. `history` contains local key, timestamp, scenario title and seed plus either a completed run bundle with its frozen inputs or a failed run reason. Use a completed entry to replay its stored timeline or export the files for use outside this browser origin.

## Planned Neon PostgreSQL schema

Use an isolated `simulator` schema on Neon. The Phase 0 simulator writes no database rows and has no Alembic revision. The legacy `0001_phase0` migration is for the historical SOS prototype.

| Planned table | Keys and relevant columns |
| --- | --- |
| `simulator.scenarios` | PK `id UUID`, unique `slug TEXT`, `title TEXT`, `created_at TIMESTAMPTZ`. |
| `simulator.scenario_versions` | PK `id UUID`, FK `scenario_id`, `revision INT`, `schema_version INT`, `scenario_hash TEXT`, bounded `payload JSONB`, `created_at`; unique `(scenario_id, revision)`. |
| `simulator.comparisons` | PK `id UUID`, FK `scenario_version_id`, unique `idempotency_key`, `request_hash`, `seed`, `status`, `started_at`, `finished_at`, `failure_code`. |
| `simulator.strategy_runs` | PK `id UUID`, FK `comparison_id`, `strategy`, `status`, bounded `result JSONB`, `metrics JSONB`, `manifest JSONB`; unique `(comparison_id, strategy)`. |

Before migration, freeze state transitions and data bounds, implement foreign keys and status checks, and verify concurrent idempotency and retention. Keep large experiment artifacts in local exports. Use pooled TLS at runtime and a separate direct migration credential. See [Architecture](ARCHITECTURE.md) and [Deployment](DEPLOYMENT.md).
