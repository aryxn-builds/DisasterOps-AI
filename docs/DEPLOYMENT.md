# Simulator deployment and operations

## Current local entry points

```powershell
python -m pip install -r requirements.txt
python -m disasterops.simulator validate
python server.py
```

Use the loopback URL printed by the server. The file-based Phase 0 runtime does not require a configured database, cloud account or provider key.

## Optional private demo

Use two projects in the same Vercel Hobby account and one Neon Free project for private personal research. One Vercel project serves the Next.js workbench and the other runs FastAPI as a Python Function. Enable **All Deployments → Vercel Authentication** on both projects before their first deployments. This covers production, previews, aliases and generated URLs. Keep reviewer access limited to approved accounts. [Vercel FastAPI support](https://vercel.com/docs/frameworks/backend/fastapi) · [Deployment Protection](https://vercel.com/docs/deployment-protection) · [Hobby plan](https://vercel.com/docs/plans/hobby).

### Provision and migrate Neon

1. Create a separate simulator database on Neon Free. Use a migration owner for schema changes. From an authorized admin connection, run `CREATE ROLE sim_runtime LOGIN;` to create the runtime login. Set its password via a secure database client, such as the interactive `\password sim_runtime` command in `psql`. This SQL-created role receives the explicit privileges granted below. Grant it database `CONNECT` if your project restricts it.
2. Copy a **direct** connection string for the migration owner into the release shell as `MIGRATION_DATABASE_URL`. Keep it in that shell or the release secret manager. Install `requirements-hosted.txt` and apply the hosted migrations from the repository root.

   ```powershell
   python -m pip install -r requirements-hosted.txt
   python -m alembic -c alembic-hosted.ini upgrade head
   ```

3. Run [grant_runtime.sql](../hosted_migrations/grant_runtime.sql) as the migration owner. Only the deployed runtime receives the **pooled** `sim_runtime` connection string. The driver uses certificate and hostname verification, required channel binding and Neon's transaction pooler. The migration connection uses the direct endpoint. [Neon plans](https://neon.com/docs/introduction/plans) · [Neon pooling](https://neon.com/docs/connect/connection-pooling).

### Configure the Vercel projects

Generate the shared token locally with `python -c "import secrets; print(secrets.token_urlsafe(32))"`. Set it as a server-side environment variable in both Vercel projects. Put the database password into the backend project's environment. Keep secrets out of chat, Git and `NEXT_PUBLIC_*` variables.

| Vercel project | Settings |
| --- | --- |
| FastAPI backend | Import `phase-6-hosting` using the repository root and the FastAPI preset. The root [vercel.json](../vercel.json) selects the function options, [app.py](../app.py) exports the ASGI app, and `.python-version` selects Python 3.14. Add `DATABASE_URL` (pooled Neon runtime role) and `SIM_INTERNAL_TOKEN`. |
| Next.js frontend | Import the same branch with root directory `frontend` and the Next.js preset. Use the hosted build in [frontend/vercel.json](../frontend/vercel.json). Set `SIM_API_URL` to the backend's `https://<project>.vercel.app` origin and add the same `SIM_INTERNAL_TOKEN`. |

For a production demo, set `phase-6-hosting` as the production branch on both Vercel projects. For a preview demo, point the frontend Preview environment at the backend Preview origin and scope Trusted Sources to that environment pair. [Vercel branch deployments](https://vercel.com/docs/git).

In the **backend** project's **Settings → Deployment Protection → Trusted Sources**, authorize the **frontend** project in the same account. Keep the frontend and backend environments matched, such as Production to Production. Enable Vercel OIDC on the frontend project. The proxy obtains a short-lived workload token server-side. The backend additionally checks `SIM_INTERNAL_TOKEN` on all data routes. The proxy allows only simulator routes, checks browser write origins and forwards no browser cookies or authorization headers. Hosted runs use fixture agents. [Trusted Sources](https://vercel.com/docs/deployment-protection/methods-to-bypass-deployment-protection#trusted-sources) · [Vercel OIDC](https://vercel.com/docs/oidc).

Use a Vercel function region near the chosen Neon branch and run larger benchmarks locally. The hosted comparison deadline is 20 seconds and each result bundle is capped at 2 MiB. Verify that the deployed Python bundle fits the standard 500 MB uncompressed limit. Keep both projects on Hobby and the database on Neon Free. [Function limits](https://vercel.com/docs/functions/limitations) · [Vercel Hobby limits](https://vercel.com/docs/plans/hobby) · [Neon plans](https://neon.com/docs/introduction/plans).

### Release verification

1. Check each preview, production alias and generated URL from a signed-out browser. This passive smoke command verifies anonymous denial without credentials. Run it against your own approved demo URLs after provisioning.

   ```powershell
   python scripts/check_private_hosting.py --vercel-url https://FRONTEND.vercel.app --backend-url https://BACKEND.vercel.app
   ```

2. Repeat `--vercel-url` and `--backend-url` for generated deployment URLs and aliases. Then sign in as an approved reviewer. Save a synthetic variant, run all three strategies, reload in a fresh authorized browser and download a replay CSV. Check that the optimizer manifest identifies OR-Tools CP-SAT and that the agent manifest says `fixture`. Sign out and recheck the saved URL and direct API.
3. After an idle interval, measure the first authorized request and confirm already-saved comparisons are available. The application gives a retry message on upstream connection or authentication failures. If interrupted, a comparison is marked failed after its lease on the next check or start. An explicit new run uses a new idempotency key.
4. Verify the provider dashboards show only the intended free projects and review their usage. The runtime caps stored versions and comparisons to keep the demo bounded. Keep JSON/CSV copies and use the local runner for experiments and outages.

The local PostgreSQL and browser verification is recorded in the [benchmark report](BENCHMARK_REPORT.md). Vercel reviewer sign-in, Trusted Sources and Neon endpoint connectivity require deployed-project verification. [Legacy operations](legacy/README.md) apply only to the old SOS app.
