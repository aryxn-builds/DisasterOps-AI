# Simulator security

## Implemented controls

- `server.py` binds to loopback. The Phase 0 application lists only packaged fixtures, has no configured outbound service and performs no database writes. IDs resolve through a fixed catalogue rather than caller-supplied filesystem paths.
- HTTP validation permits JSON only and bounds raw input at 256 KiB. Typed checks reject malformed fields and missing references. Error detail retains paths and omits submitted values. The local CLI bounds files to the same size.
- Local simulation only reads validated input. Run exports use four fixed filenames. Paired comparisons keep both run directories and the summary under a new directory. Existing exports are preserved and generated artifacts are excluded from Git.
- The offline optimizer has model-size and solve-time bounds. The engine rejects a whole invalid batch before it reserves anything. The validator checks the current directed graph and resource state independently from CP-SAT.
- The static workbench uses a restrictive content security policy. The simulator provides no public registration, messaging, SMS or hosted endpoint.

## Before hosted use

Enable Vercel All Deployments protection and authenticate the server-to-server Render request using a generated `SIM_INTERNAL_TOKEN`. Reject direct untrusted calls and protect every data route. Keep credentials server-side, require TLS, split Neon runtime and migration roles, and test anonymous denial, bounded request/load behavior and lifecycle recovery.

Send only synthetic, allowlisted fields to permitted providers. Keep hosted model use disabled by default. Require bounded timeouts and spend-safe settings before enabling a provider. Record effective model and fallback without secrets or raw private input.

Fixture validation is not a hosted threat assessment. [Bug and technical report](BUG_AND_TECHNICAL_REPORT.md) tracks remaining checks. [Historical SOS security](legacy/README.md) describes the separate prototype.
