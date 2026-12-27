# Simulator architecture decisions

| Decision | Status | Rationale and consequence |
| --- | --- | --- |
| SIM-ADR-001. Simulator-first product | Adopted | The main deliverable is reproducible synthetic scenario comparison. Make the Phase 0 simulator the default app and keep the SOS app separate, including its prior tests and docs. |
| SIM-ADR-002. Local scenario v1 first | Adopted | Use strict versioned JSON and one fixture without cloud or DB dependencies. Reuse the same validation from CLI and HTTP. |
| SIM-ADR-003. Deterministic shared constraints | Adopted | Nearest reachable, optimizer and agent-assisted optimizer use shared eligibility and resource rules. Validate an allocation before it changes simulated state. |
| SIM-ADR-004. Fixture-first agents | Adopted direction | Default to zero external calls. Optional local/free paths are available by phase. Hosted preference is Grok then Gemini when authorized, with deterministic fallback and explicit mode labels. |
| SIM-ADR-005. Hosted demo boundary | Planned | Use Vercel, Render and Neon only for authorized private demos. Keep JSON/CSV portability and local batch runs. |
| SIM-ADR-006. Evaluation revisions | Open | Freeze event tie ordering, interruption/release semantics, baseline/solver objective and budget during Phases 1–2, then record changes and sensitivity assumptions. |

Historical prototype decisions remain in [the legacy ADRs](legacy/DECISIONS.md). Update this current file when a simulator decision changes. Document consequences in the affected owning contracts.
