# Simulator deployment and operations

## Current local entry points

```powershell
python -m pip install -r requirements.txt
python -m disasterops.simulator validate
python server.py
```

Use the loopback URL printed by the server. The file-based Phase 0 runtime does not require a configured database, cloud account or provider key.

## Optional private demo (planned)

Use Vercel for the Next.js frontend, Render for FastAPI and one Neon project for simulator PostgreSQL. Enable Vercel authentication on all deployed URLs. Forward only authorized simulator requests through the server-side proxy and require `SIM_INTERNAL_TOKEN` on Render. Keep file exports for cold-start, account or quota failures.

| Configuration | Purpose |
| --- | --- |
| `DATABASE_URL` and `MIGRATION_DATABASE_URL` | Pooled TLS runtime and separate direct migration connection. |
| `RENDER_API_URL` and `SIM_INTERNAL_TOKEN` | Vercel server-only backend origin and shared proxy credential. |
| `LLM_MODE` and `ALLOW_GROK` | Backend mode and cost control. Planned defaults are `fixture` and `false`. |
| `XAI_API_KEY` / `XAI_MODEL` and `GEMINI_API_KEY` / `GEMINI_MODEL` | Optional provider credentials and configured models. |
| `OLLAMA_BASE_URL` and `OLLAMA_MODEL` | Optional local inference settings. |

Keep paid services and top-ups disabled for the zero-spend plan. Verify current plan limits, access without credentials, migration/restore and cold-start behavior before any approved hosted demo. The [approved design specification](SIMULATOR_ROADMAP.md) contains the official service links. [Legacy operations](legacy/DEPLOYMENT.md) apply only to the old SOS app.
