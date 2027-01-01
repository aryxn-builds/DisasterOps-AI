# Coding agent instructions

Use the checked-out branch and working tree as evidence. Preserve existing changes and behavior in the simulator. The former SOS application is preserved in the Git archive described in [Legacy history](docs/legacy/README.md).

1. Start with [agent.md](docs/agent.md) and the [documentation index](docs/README.md). Before implementing, read [Project context](docs/PROJECT_CONTEXT.md), [Guardrails](docs/GUARDRAILS.md), [Architecture](docs/ARCHITECTURE.md), [System design](docs/SYSTEM_DESIGN.md), [Roadmap](docs/ROADMAP.md), and [Decisions](docs/DECISIONS.md).
2. Identify the requested phase, entry points, dependencies and changes to schema, API, infrastructure or trust boundaries. State a concise plan for non-trivial work and get authorization for material scope changes.
3. Implement the smallest coherent change with typed inputs, explicit validation and modular boundaries. Keep optimization deterministic and testable. Validate agent outputs and separate advice from execution.
4. Add relevant regression tests and run applicable checks. Update the owning contracts, benchmark evidence, bug report and roadmap as described in [agent.md](docs/agent.md). Report measured results, skipped checks, security implications and remaining work.
5. Use synthetic data. Keep secrets and personal information out of code, fixtures, prompts, logs and reports. Follow [Guardrails](docs/GUARDRAILS.md), [Security](docs/SECURITY.md) and [Development guidelines](docs/DEVELOPMENT_GUIDELINES.md).

The simulator never dispatches, books a real resource or provides medical advice. Preserve any legacy SOS acknowledgment and responder-confirmation guarantees when touching that prototype. Never commit, push, deploy, incur charges or take risky external actions without explicit authorization.
