# Simulator API contracts

Implemented routes are relative to `/api/v1/sim` and available through the local [simulator app](../disasterops/simulator/api.py).

| Method and path | Behavior |
| --- | --- |
| GET /scenarios | Array of summaries. A summary includes `id`, `title`, `schema_version`, `seed`, `horizon_minutes` and six collection counts. |
| GET /scenarios/{scenario_id} | Full bundled scenario. Unknown identifiers return 404. |
| GET /schema | Generated scenario v1 JSON Schema, including event variants. |
| POST /scenarios/validate | Read-only validation of an `application/json` body. Returns a summary on success. The operation does not save scenarios. |

Validation returns 415 for the wrong media type, 413 beyond 256 KiB, and 422 for malformed JSON or contract violations. A 422 body has `detail` entries with `loc` (field names and zero-based indexes), `type` and `msg`. Unexpected fields are identified at the containing object to keep arbitrary keys out of error output.

The root page is a local workbench and `/openapi.json` provides the machine-readable API contract. The workbench and API serve locally without CDN assets. Phase 1 runs and exports via the CLI; there is no HTTP run operation yet. Scenario version saves, hosted comparisons and run status remain planned. See [export formats](DATA_SCHEMA.md#implemented-phase-1-export-contract) and [the product specification](SIMULATOR_ROADMAP.md). [Legacy SOS contracts](legacy/README.md) apply only to the archived prototype.
