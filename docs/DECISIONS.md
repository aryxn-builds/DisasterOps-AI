# Simulator architecture decisions

| Decision | Status | Rationale and consequence |
| --- | --- | --- |
| SIM-ADR-001. Simulator-first product | Adopted | The main deliverable is reproducible synthetic scenario comparison. Make the Phase 0 simulator the default app and keep the SOS app separate, including its prior tests and docs. |
| SIM-ADR-002. Local scenario v1 first | Adopted | Use strict versioned JSON and one fixture without cloud or DB dependencies. Reuse the same validation from CLI and HTTP. |
| SIM-ADR-003. Deterministic shared constraints | Adopted | Nearest reachable, optimizer and agent-assisted optimizer use shared eligibility and resource rules. Validate an allocation before it changes simulated state. |
| SIM-ADR-004. Fixture-first agents | Implemented in Phase 3 | Default to zero external calls. The CLI can use local Ollama or an explicitly enabled hosted provider. Hosted preference is Grok then Gemini, with deterministic fallback. Record configured and effective modes in the trace. |
| SIM-ADR-005. Hosted demo boundary | Planned | Use Vercel, Render and Neon only for authorized private demos. Keep JSON/CSV portability and local batch runs. |
| SIM-ADR-006. Deterministic baseline execution | Adopted for Phase 1 | Complete due travel, apply external updates, queue arrivals and plan. Prefer the nearest capable, free, reachable team and shortest eligible onward route. Reserve whole demand, release interrupted reservations and keep completed capacity occupied. |
| SIM-ADR-007. Bounded batch optimization | Adopted for Phase 2 | Solve by tick with one worker and fixed bounds. Maximize urgency-weighted demand, minimize planned response delay, then prefer stable ranks. Apply only independently validated trips and record any fallback. [Model details](PHASE_2_ARCHITECTURE.md) |
| SIM-ADR-008. One-way dead-end repair | Adopted in Phase 2 revision 2 | Apply at most one feasible two-trip repair per tick batch when the selected destination would strand another pending incident's sole eligible team. Reserve the revised first trip after independent validation and plan any follow-up from live simulation state. [Repair details](PHASE_2_ARCHITECTURE.md#one-way-dead-end-repair) |
| SIM-ADR-009. Evidence-bounded agent priorities | Adopted in Phase 3 | Keep observations in a versioned sidecar. A fresh consistent signal may raise a solver weight by one urgency level. Both agent decisions must match the current evidence and snapshot. Keep base weights on fallback and use the same solver constraints for all advisor outcomes. [AI architecture](AI_ARCHITECTURE.md) |
| SIM-ADR-011. Isolated advisory execution and matched cohorts | Adopted in Phase 3 revision 2 | Bind validated observations and budget per simulation, record configured model IDs and actual calls, and run fixture and rules cohorts against the same sidecar. Keep provider results outside the execution authority. [AI architecture](AI_ARCHITECTURE.md) |

Historical prototype decisions remain in [the legacy ADRs](legacy/README.md). Update this current file when a simulator decision changes. Document consequences in the affected owning contracts.
