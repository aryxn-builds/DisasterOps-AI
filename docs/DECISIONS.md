# Simulator architecture decisions

| Decision | Status | Rationale and consequence |
| --- | --- | --- |
| SIM-ADR-001. Simulator-first product | Adopted | The main deliverable is reproducible synthetic scenario comparison. Make the Phase 0 simulator the default app and keep the SOS app separate, including its prior tests and docs. |
| SIM-ADR-002. Local scenario v1 first | Adopted | Use strict versioned JSON and one fixture without cloud or DB dependencies. Reuse the same validation from CLI and HTTP. |
| SIM-ADR-003. Deterministic shared constraints | Adopted | Nearest reachable, optimizer and agent-assisted optimizer use shared eligibility and resource rules. Validate an allocation before it changes simulated state. |
| SIM-ADR-004. Fixture-first agents | Adopted direction | Default to zero external calls. Optional local/free paths are available by phase. Hosted preference is Grok then Gemini when authorized, with deterministic fallback and explicit mode labels. |
| SIM-ADR-005. Hosted demo boundary | Planned | Use Vercel, Render and Neon only for authorized private demos. Keep JSON/CSV portability and local batch runs. |
| SIM-ADR-006. Deterministic baseline execution | Adopted for Phase 1 | Complete due travel, apply external updates, queue arrivals and plan. Prefer the nearest capable, free, reachable team and shortest eligible onward route. Reserve whole demand, release interrupted reservations and keep completed capacity occupied. Phase 2 solver objective and budget are open. |

Historical prototype decisions remain in [the legacy ADRs](legacy/README.md). Update this current file when a simulator decision changes. Document consequences in the affected owning contracts.
