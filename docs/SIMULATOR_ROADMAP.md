# DisasterOps AI

## Simulator product and engineering roadmap

**A local-first, multi-agent research simulator for disaster response and resource allocation.**

Create a synthetic disaster scenario, change conditions, compare allocation strategies, and export a reproducible experiment. The first demo should answer one question clearly: when a road closes and a hospital loses capacity, how does agent-assisted planning change which incidents can be served?

| Decision | Selected direction |
| --- | --- |
| Product | A single-operator research workspace with scenarios, simulation runs, comparisons and exports. |
| Research | Compare nearest reachable dispatch, deterministic optimization and multi-agent-assisted optimization under matched conditions. |
| Interface | White canvas, near-black text, restrained blue actions and a small teal accent. Three views with a consistent layout. |
| Local run | Python simulation and a local web interface. JSON fixtures and artifacts allow an offline run after dependencies are installed. |
| Optional hosted demo | Vercel Hobby frontend, Render Free FastAPI backend and Neon Free PostgreSQL. Access restricted to invited reviewers. |
| Models | Grok first and Gemini second in authorized hosted demo mode. The zero-spend default uses deterministic fixtures, with local model support for a live AI experiment. |

### Scope decision

The simulator replaces SMS and physical-device verification as the path to the research milestone. Use structured synthetic incidents, teams, hospitals and events. Keep OTP, SMS, messaging, live GPS, citizen registration, emergency-service integration, field dispatch, real hospital inventory, drone feeds and satellite ingestion outside this roadmap.

The repository already has a separate working SOS demo and PostgreSQL-backed startup. Preserve that code and its tests. Give the simulator a separate entry point, API namespace and data model so research runs can start without legacy accounts or database migrations. Move any still-useful simulation evidence or workflow ideas across that boundary deliberately.

**First success:** run a seeded flood scenario, introduce a closure, compare three strategies, inspect a changed assignment and export the evidence. The full research gate adds repeatable runs and a clearly identified real-model or fixture mode.

## 1. End-to-end experience

### Scenarios

1. Start from a bundled flood scenario or import a versioned JSON file. The reference scenario has 20 incidents, four teams, three facilities and a small directed road graph.
2. Clone a scenario to make a variant. Edit incident arrival, demand, urgency, team availability, facility capacity and timed road closures through labeled controls. Import or export the scenario as JSON.
3. Review validation results before a run. Unknown node IDs, out-of-range values, broken references and invalid event times appear beside the relevant field. A run reads a frozen version so later edits cannot alter earlier results.

### Run

4. Choose one strategy or **Compare strategies**, set the seed and horizon, and optionally turn agent assistance on. The hosted UI offers the provider modes permitted by the server. Keep the initial form to scenario, seed and strategies. Place model and time-limit settings under **Advanced**.
5. Start the run and show a concise status. Watch a simulated timeline of incident arrivals, closures, resource changes and assignments. Select an incident to see its route, allocation decision and any reason it is unserved.
6. Replay the timeline from recorded events. Create a new run to test a changed assumption. The clock and all resource movement are simulated.

### Results

7. Compare results side by side using the same scenario and seed. Show served demand, unserved incidents, response time and hard-constraint violations first. Show solver status and effective provider/model beside the run details.
8. Open **Decision trace** to inspect evidence IDs, suggested priorities, accepted or rejected suggestions, and why a plan changed. Treat any provider failover or rules fallback as a visible run outcome.
9. Download the scenario JSON, manifest JSON and results CSV. Keep saved runs available through the local files or hosted run history. Include failed runs in the history with their reason.

**Demo sequence:** Compare a normal flood run with a variant where an edge closes midway and one hospital's capacity drops. Inspect one affected incident, then export both runs.

### Desktop workbench sketch

```workbench
DisasterOps AI             Scenarios         Run         Results
Scenario controls | Road graph and timeline
Flood scenario     | Review closed edges, selected routes and events
Seed and strategy  | Select an incident to inspect its decision
Run comparison     | Served demand   Response time   Unserved
```

## 2. UI and interaction specification

Use a restrained, light research workspace. White and near-black dominate. The approximate accent budget is **8% blue and 2% teal**, measured by visual emphasis rather than pixels.

| Token | Value and use |
| --- | --- |
| Canvas and ink | `#FFFFFF` canvas, `#111111` main text. |
| Surfaces and controls | `#F5F5F5` panel surface, `#E5E5E5` dividers, `#737373` control borders, `#525252` secondary text. |
| Blue | `#2563EB` primary action and focus, `#1D4ED8` hover, `#1E40AF` pressed, `#EFF6FF` selected background. |
| Teal | `#0F766E` with `#F0FDFA` tint for completed or validated states and one comparison series. |
| Typography | System sans stack. 28-32 px page title, 18-20 px section title, 14-16 px body, 13 px labels. Tabular numerals for metrics. |
| Spacing | 4, 8, 12, 16, 24 and 32 px. Page padding 24 px desktop and 16 px mobile. Cards 16 px. Form gaps 12 px. Section gaps 24 px. |
| Controls | 44 px minimum primary touch target, 8 px button/input radius and 10 px card radius. Use borders for surfaces and a small shadow for dialogs. |

### Layout

- Keep the header to the product name and **Scenarios**, **Run** and **Results**. Place the main action where it is used. Use one prominent blue button per actionable panel, a bordered white secondary button and a text link for tertiary actions.
- At desktop widths of 1024 px and above, place controls in a 280-320 px left column and the graph/timeline in the main column. Keep detailed results below the summary. At tablet widths, let the controls collapse. On mobile, stack controls, graph and timeline and keep wide tables inside labeled scroll regions.
- Draw a synthetic road graph with thin neutral edges, node labels and selected paths. Use a dashed edge and text label for a closure. In comparisons, distinguish series with labels, markers or line styles. Show warnings and errors using neutral contrast, an icon and a direct message.
- Keep transitions subtle and honor reduced motion. Use native or accessible dialogs with Escape and focus return. Show useful pending, empty, validation, warm-up, failure and fallback states. Aim for WCAG 2.2 AA contrast and verify keyboard flow and zoom.
- Use text and controls that help the operator act. Skip decorative banners, chat bubbles, gradients, glass effects, AI badges, stock photography and animation-heavy dashboards.

## 3. Simulation and allocation model

### Data and clock

Use a seeded event queue, integer simulated minutes and stable ordering by time, event type and stable ID. A scenario defines graph nodes and directed edges with travel times, incident arrivals and urgency, required team capabilities, available teams and facilities, facility capacities and timed events. A versioned snapshot holds the state passed to each planner. Preserve the original inputs and record changes as events.

| Event | Effect in the first version |
| --- | --- |
| Incident arrives | Add it to the pending queue. Keep unknown or conflicting needs visible. |
| Road closes or reopens | Update traversable edges and route options for pending assignments. |
| Team becomes unavailable | Remove it from new assignments. Record any affected active trip as interrupted. |
| Facility capacity changes | Recalculate pending eligibility. Record any affected in-flight commitment for review and preserve reservation history. |
| Team arrives or finishes | Record simulated arrival, complete the assignment and make the team available at the modeled return time. |

### Strategies

- **Nearest reachable:** Process eligible incidents in the configured urgency and arrival order. Use the quickest eligible reachable free team and a compatible facility, with stable tie-breaking.
- **Optimizer only:** Build a bounded OR-Tools assignment model. First maximize eligible demand served under the scenario's urgency policy, then reduce total planned arrival delay. Resolve remaining ties by stable IDs. Record feasible, optimal, infeasible or timed-out status.
- **Agent-assisted optimizer:** Feed validated agent assessments and bounded priority recommendations into the **same** solver, with the same hard constraints and time budget. Record the recommendations and the effective planner input.

NetworkX calculates shortest travel times over open directed edges. Hard constraints enforce team and route eligibility, availability, facility capacity and a single active assignment per team. The allocator reserves capacity when a simulated assignment is accepted and releases it on interruption or cancellation according to the scenario. Check every candidate independently before applying it. Leave infeasible incidents visible with a reason. Version one replans pending work at material events and records interrupted work explicitly. Full field-style rerouting can wait.

## 4. Multi-agent system and provider policy

| Agent | Responsibility and reviewable output |
| --- | --- |
| Incident Intelligence | Review structured synthetic observations and missing or conflicting fields. Return evidence IDs, candidate incident links, a bounded urgency recommendation and unresolved flags. |
| Resource & Route | Read the current snapshot. Call deterministic routing and availability tools. Return eligible team/facility options, travel times, constraints and unavailable reasons. This node runs without a model. |
| Rescue Coordinator | Review the other agents' outputs. Return a typed planning priority from an allowlist and a short evidence-based rationale. Use the shared solver and validator through the application workflow. |

Run the graph with LangGraph and Pydantic schemas. The two advisory nodes can share a single model. Expose read-only tools for incident evidence, resources and routes. Resolve every returned ID against the frozen snapshot, validate numeric bounds, and reject unsupported priorities and stale references. A model may suggest a planning priority. Only the simulator's validated allocation updates run state.

### Four execution modes

| Mode | Provider order and research label |
| --- | --- |
| Fixture default | Deterministic recorded or rule-generated agent outputs. Zero model API calls. Label **Fixture agents**. |
| Local model | One configured local Ollama model, then rules on failure. Label with the exact local model and revision. |
| Free hosted | Gemini on an eligible unbilled free-tier project, then rules. Use synthetic payloads and stay within quota. |
| Authorized hosted failover | **Grok (xAI) → Gemini → rules**. Enable Grok only with confirmed eligible credits and billing safeguards. This is the requested hosted provider order. |

Grok API usage draws on credits or paid billing. Keep it disabled under strict zero spend unless usable granted credits are confirmed and automatic top-up and invoiced overage are off. Gemini free access depends on model, project and quota. Keep paid billing disabled. Google may use free-tier inputs to improve products, so send synthetic data only. Pick and pin one schema-capable model per enabled provider after a smoke evaluation. [Grok billing](https://docs.grok.com/console/billing) · [Gemini pricing](https://aistudio.google.com/docs/pricing) · [Local Ollama](https://docs.ollama.com/api/authentication)

On timeout, rate limit, upstream 5xx or invalid structured output, use one attempt with the next eligible provider. Show configuration errors and skip unavailable credentials. Limit a hosted run to four model calls across its two advisory stages, with a five-second timeout per call and a 30-second overall warm-run budget. Run agent advice once per experiment in the first version and reuse validated advice where still applicable. Subsequent events trigger deterministic updates. Record provider/model, fallback reason and duration. For benchmark runs, pin the provider and record or abort failures explicitly. Keep fallback runs identifiable as a separate cohort.

## 5. Research design and deliverables

**Research question:** When resource availability and road access change, does multi-agent assistance improve allocation coverage or delay over an otherwise identical optimizer?

### Evaluation plan

- Freeze four scenario variants: normal capacity, road closure, hospital capacity drop, and combined disruption with conflicting incident observations. Start with ten published seeds per variant. Use paired seeds, identical incident events, graph, horizon, constraints and solver budget across strategies.
- Give each strategy the same observable inputs. Keep synthetic ground truth in the evaluator. Use a documented rules-based normalization for the optimizer-only control and validated agent normalization for the assisted arm. Record changes to urgency, eligible demand and assignments so the analysis can separate input interpretation from solver effects.
- Measure served demand as a share of eligible demand. Report unserved count and reason, median and p90 simulated response delay among served incidents, team/resource utilization, solver status and runtime, and hard-constraint violations. Show counts next to averages and tail metrics.
- For AI, measure supported evidence references, invalid output, fallback frequency and changes to assignments. Keep model-assisted results separate from fixture runs. If agents only add explanations in a particular run, evaluate explanation quality for that run.
- Compare paired differences by seed and scenario. Publish failures and limitations. Record local laptop runtime and provider latency separately from simulated arrival times.

### Run artifacts

| Artifact | Contents |
| --- | --- |
| `scenario.json` | Frozen scenario, graph, events and version. |
| `manifest.json` | Seed, scenario hash, code version, strategy and solver settings, prompt/schema version, configured and effective model, fallback events, timing. |
| `results.csv` | One row per incident and strategy with outcome, time, assigned resources and explicit reason for unmet demand. |
| `metrics.csv` / charts | Summary by scenario and strategy. Show coverage, response time, utilization and failures. |
| Decision trace | Structured inputs and accepted/rejected recommendations. Keep credentials and private data out of traces and artifacts. |

**Research gate:** a supervisor can rerun a selected fixture comparison with the same seed and reproduce its results. Save model responses or validated structured decisions for exact replay of model-assisted experiments. Label live-model reruns separately because hosted model responses can vary.

## 6. Technical architecture and interfaces

`Browser → Next.js server routes → FastAPI simulator → simulation core → JSON/CSV or Neon`

| Layer | Selected stack |
| --- | --- |
| Frontend | Next.js, React and TypeScript on Vercel. CSS Modules and design tokens. Chart.js with an accessible results table for every chart. Canvas for the small synthetic road graph. |
| Backend | Python, FastAPI, Uvicorn and Pydantic on Render. Reuse backend conventions and keep simulator code in an independent module and app entry point. |
| Domain engine | Event queue in Python, NetworkX for routing, OR-Tools CP-SAT for allocation and a deterministic candidate validator. |
| Agent orchestration | LangGraph, typed state, Grok/Gemini adapters over their SDKs, and an optional Ollama adapter. Fixture adapter for tests and the zero-key demo. |
| Persistence | Local versioned JSON/CSV for experiments. Neon PostgreSQL for hosted scenario versions and run history. SQLAlchemy and Alembic with a small isolated simulator schema. |
| Tests | pytest for engine/contracts, Playwright for UI flows, and a CLI batch runner for reproducible experiments. Pin dependencies and record versions in the experiment manifest. |

### Persistence and API boundaries

- Store named scenarios and immutable versions, comparison request/state, and one result per strategy. Use JSONB for bounded scenario and trace data. Keep large batch outputs on the laptop. Use a pooled TLS connection for runtime and a direct Neon connection for Alembic. Separate runtime and migration roles. [Neon connection guidance](https://neon.com/docs/connect/connection-pooling)
- Serve feature routes under `/api/v1/sim`. `GET /scenarios` lists saved scenarios. `POST /scenarios` creates a scenario or new version. `POST /comparisons` executes a bounded comparison from a version, seed and strategies. `GET /comparisons/{id}` returns status and summary. `GET /comparisons/{id}/exports/{format}` exports approved JSON or CSV formats.
- Issue a client idempotency key per comparison. Repeating an identical request retrieves the stored run. Conflicting requests under the same key receive a conflict. Persist run state before work and outcomes on completion. One bounded hosted run can execute at a time. Mark interrupted or expired records as failed and allow an explicit new run.
- The CLI uses the same domain engine and schemas. Batch experiments run locally. The Vercel proxy forwards only simulator operations and makes a server-to-server request to Render. Its backend credential stays server-side. Render enforces that credential on every data and run route.

## 7. Environments, accounts and keys

### What to arrange

Use **one Neon Free project**, **one Render Free web service** and **one Vercel Hobby project** when a remote demo is needed. Use the Vercel-provided URL. Enable **All Deployments + Vercel Authentication** and verify anonymous rejection on all deployed URLs before sharing access. Test Render direct access separately. Keep the local demo as the fallback for quota limits, reviewer access problems and provider downtime. [Neon plans](https://neon.com/docs/introduction/plans) · [Render Free plan](https://render.com/docs/free) · [Vercel Hobby](https://vercel.com/docs/plans/hobby) · [Vercel protection](https://vercel.com/docs/deployment-protection)

| Setting | Where it lives and when it is needed |
| --- | --- |
| `DATABASE_URL` | Render only. Pooled Neon PostgreSQL connection for the hosted app. |
| `MIGRATION_DATABASE_URL` | Local release shell or dedicated migration environment. Direct connection with the migration role. |
| `RENDER_API_URL` | Vercel server environment. Render origin targeted by the proxy. |
| `SIM_INTERNAL_TOKEN` | Same generated random secret on Vercel server and Render. Proxy authentication. |
| `XAI_API_KEY`, `XAI_MODEL` | Render or local backend. Optional. Enable only for approved Grok mode. Model ID is configuration, not a secret. |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Render or local backend. Optional. Unbilled project and eligible model for free Gemini mode. |
| `LLM_MODE`, `ALLOW_GROK` | Backend mode and Grok feature switch. Default `fixture` and `false`. |
| `OLLAMA_BASE_URL`, `OLLAMA_MODEL` | Optional local backend configuration for the local agent mode. |

Obtain Grok and Gemini API keys only if using those modes. The basic hosted demo requires database credentials and one generated internal token. Use dashboard sign-ins and a repo connection to set up hosting. Keep application credentials in server-side environment settings. Avoid putting secrets in `NEXT_PUBLIC_*`, reports, Git or browser code. [Grok API setup](https://docs.grok.com/developers/quickstart) · [Gemini key setup](https://aistudio.google.com/docs/api-key)

**Free-tier operating rule:** keep paid add-ons and automatic top-ups off. For strict zero spend, leave Render without a payment method where the account permits it. Render Free sleeps after 15 idle minutes and can take about a minute to wake. Treat its filesystem as temporary. Offer a warm-up state and run heavy benchmarks locally. Recheck allowances before hosting. If a planned step requires billing, use the local path. [Render free limits](https://render.com/docs/free)

## 8. Implementation phases and acceptance

| Phase | Build | Completion check |
| --- | --- | --- |
| **0. Scope and fixtures** | Separate simulator entry point, versioned schema, one flood fixture and published metrics. | Fixture loads offline. Invalid references fail with field-level messages. |
| **1. Engine and baseline** | Event clock, local graph, incident/team/facility rules, nearest reachable policy and CLI exports. | Same scenario and seed produce the same results. Closure, unreachable, busy-team and depleted-capacity fixtures pass. |
| **2. Optimization** | OR-Tools model, independent feasibility validator, replanning of pending work and paired comparison runner. | Known tiny optimum matches expectation. Unserved cases and solver timeout are visible. Hard constraints pass across all reference seeds. |
| **3. Multi-agent** | Three LangGraph stages, fixture adapter, validated outputs, optional local and hosted adapters, trace and fallback. | Invalid JSON, fabricated IDs, stale evidence, quota and timeout tests pass. Fixture results are replayable and a configured live run records its effective model. |
| **4. Product UI** | Scenarios, Run and Results views, timeline replay, saved comparisons and export. | One full browser flow works on desktop and mobile. Keyboard, loading, failure, fallback and download states are checked. |
| **5. Research package** | Run the paired matrix, export manifests and CSVs, plot outcomes, discuss limitations and prepare the demo. | An independent rerun reproduces a chosen fixture comparison. Live and fixture outcomes are identified. |
| **6. Optional private hosting** | Connect Neon, Render and Vercel with protected access, free-tier controls and an offline demo backup. | Anonymous frontend and direct API access are rejected. Cold start, saved-run recovery and disabled-provider behavior are smoke-tested. |

### Release checklist

- Run a base scenario and a closure variant. Show how a specific incident's assignment changed and cite its evidence and constraints.
- Check every saved decision for route, team and capacity feasibility. Review unserved and failed runs as part of the experiment.
- Deliver the scenario set, exported results, charts, rerun instructions and a short limitations section. Include at least one real-model cohort if the academic deliverable requires measured AI behavior. Use local inference or eligible free Gemini if Grok credits are unavailable.
- Keep the app and hosted workspace private. A hosted demo is elective. The research outcome and local demo remain deliverable without cloud accounts or provider keys.

### References

[Existing repository roadmap](ROADMAP.md) · [Existing agent design](AI_AGENT_DESIGN.md) · [Existing evaluation protocol](../TESTING_STRATEGY.md) · [NetworkX documentation](https://networkx.org/documentation/stable/) · [OR-Tools installation](https://developers.google.com/optimization/install)
