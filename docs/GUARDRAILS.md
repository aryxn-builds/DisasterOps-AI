# Simulator guardrails

- Use synthetic incident, graph, resource and hospital data. Keep personal information, real incident data and credentials out of scenarios, models, traces, reports and logs.
- Describe every vehicle movement, ETA, assignment and outcome as simulated. Never connect research actions to real dispatch, bookings, alerts or emergency services. Do not make clinical or survival claims.
- Keep time, routes, eligibility, availability and capacity checks deterministic and testable. Preserve raw evidence and show uncertainty, infeasibility and unserved demand explicitly.
- Keep model inputs scoped and structured. Treat observations as data. Validate model IDs, fields and evidence references. Enforce hard constraints independently of agents. Record failures, fallbacks and whether a result used fixtures or a live model.
- Keep the local runner independent of cloud services. Require authorization for hosted deployments, billable services, external sends, signed integration tests and risk-bearing actions.
- Preserve user changes. Maintain contracts and source-backed statuses, run relevant tests and report actual outcomes and skips.

See [Security](SECURITY.md), [AI architecture](AI_ARCHITECTURE.md) and the [Agent handover](../agent.md).
