# Simulator deployment and operations

## Current local entry points

```powershell
python -m pip install -r requirements.txt
python -m disasterops.simulator validate
python server.py
```

Use the loopback URL printed by the server. The file-based Phase 0 runtime does not require a configured database, cloud account or provider key.

## Optional private demo

Use one Neon Free project, one Render Free web service and one Vercel Hobby project for personal research. Enable **All Deployments → Vercel Authentication** before uploading this application to Vercel. The setting covers production, previews, aliases and generated deployment URLs, and Vercel currently offers it on Hobby. The workbench relies on this platform gate for reviewer sign-in. Keep project access limited to approved reviewers. [Vercel protection](https://vercel.com/docs/deployment-protection) · [Free production protection](https://vercel.com/changelog/protect-production-deployments-for-free-on-every-plan) · [Hobby plan](https://vercel.com/docs/plans/hobby).

### Provision and migrate Neon

1. Create a separate simulator database on Neon Free. Use a migration owner for schema changes. From an authorized admin connection, run `CREATE ROLE sim_runtime LOGIN;` to create the runtime login. Set its password via a secure database client, such as the interactive `\password sim_runtime` command in `psql`. This SQL-created role receives the explicit privileges granted below. Grant it database `CONNECT` if your project restricts it.
2. Copy a **direct** connection string for the migration owner into the release shell as `MIGRATION_DATABASE_URL`. Keep it in that shell or the release secret manager. Install `requirements-hosted.txt` and apply the hosted migrations from the repository root.

   ```powershell
   python -m pip install -r requirements-hosted.txt
   python -m alembic -c alembic-hosted.ini upgrade head
   ```

3. Run [grant_runtime.sql](../hosted_migrations/grant_runtime.sql) as the migration owner. Only the deployed runtime receives the **pooled** `sim_runtime` connection string. The driver uses certificate and hostname verification, required channel binding and Neon's transaction pooler. The migration connection uses the direct endpoint. [Neon plans](https://neon.com/docs/introduction/plans) · [Neon pooling](https://neon.com/docs/connect/connection-pooling).

### Configure Render and Vercel

Generate the shared token locally with `python -c "import secrets; print(secrets.token_urlsafe(32))"`. Paste it directly into the two provider secret stores. Use a protected channel for release access and keep the token and database passwords out of chat, Git and frontend build variables.

| Provider | Settings |
| --- | --- |
| Render Free | Connect the approved source branch with [render.yaml](../render.yaml). Use `plan: free`, the listed start/build commands, `/healthz`, and manual deploys. Add `DATABASE_URL` (pooled Neon runtime role) and `SIM_INTERNAL_TOKEN`. |
| Vercel Hobby | Set root directory to `frontend`. Use the Next.js preset and `npm run build:hosted` from [vercel.json](../frontend/vercel.json). Add server-side `RENDER_API_URL` (HTTPS `*.onrender.com` origin) and `SIM_INTERNAL_TOKEN`. Enable All Deployments protection before the first deployment. |

Keep the Render backend public only at the network level. Its data and run routes enforce the shared credential, and its unauthenticated health endpoint returns a minimal status. The Vercel proxy allows only simulator operations, checks the origin of browser writes and forwards no browser cookies or authorization headers. Hosted runs use fixture agents and need no Grok, Gemini or Ollama credentials.

Render Free sleeps after 15 idle minutes and may take about a minute to wake. Keep the service on Free, avoid keep-alive traffic and run larger batches locally. Keep paid services and top-ups off and confirm that the current account permits each selected free tier before provisioning. [Render Free](https://render.com/docs/free) · [Vercel Hobby limits](https://vercel.com/docs/plans/hobby) · [Neon plans](https://neon.com/docs/introduction/plans).

### Release verification

1. Check each preview, production alias and generated URL from a signed-out browser. This passive smoke command verifies anonymous denial without credentials. Run it against your own approved demo URLs after provisioning.

   ```powershell
   python scripts/check_private_hosting.py --vercel-url https://PROJECT.vercel.app --vercel-url https://DEPLOYMENT.vercel.app --render-url https://SERVICE.onrender.com
   ```

2. Sign in as an approved Vercel reviewer. Save a synthetic variant, compare strategies, reload in a fresh authorized browser, reopen replay and download a CSV. Verify the hosted result is fixture-only. Sign out and verify the saved URL and direct export still require access.
3. After 15 idle minutes, measure the first authorized request and confirm already-saved comparisons are available after wake-up. The application gives a retry message when the service returns a warm-up page or there is a connection failure. If interrupted, a comparison is marked failed after its lease on the next status check or start. An explicit new run uses a new idempotency key.
4. Verify the provider dashboards show only the intended free projects and review their usage. The runtime caps stored versions and comparisons to keep the demo bounded. Keep JSON/CSV copies and use the local runner for experiments and outages.

The local PostgreSQL and browser verification is recorded in the [benchmark report](BENCHMARK_REPORT.md). The provider sign-in, hosted cold start and quota checks apply to the deployed projects. [Legacy operations](legacy/README.md) apply only to the old SOS app.
