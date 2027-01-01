"use client";

import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { readUtf8Json } from "./local";
import { closedAt, RoadGraph } from "./road-graph";
import { describeChange, Issues } from "./scenario-editor";
import {
  minuteLabel,
  prettyId,
  strategies,
  strategyLabels,
  strategyNotes,
  words,
  type Issue,
  type RunBundle,
  type Scenario,
  type Strategy,
  type TraceEvent,
} from "./model";

export function describeEvent(event: TraceEvent) {
  const { details } = event;
  if (details.event) return describeChange(details.event);
  if (details.incident_id)
    return `${prettyId(details.incident_id)} · ${words(event.type)}${details.reason ? ` (${words(details.reason)})` : ""}`;
  if (event.type === "optimizer_decision")
    return `Optimizer · ${words(details.status ?? "decision")}${details.fallback_reason ? ` · fallback: ${words(details.fallback_reason)}` : ""}`;
  if (details.effective_priorities)
    return `Agent advice · ${details.effective_priorities.length} priority changes`;
  return words(event.type);
}

export type Choice = { key: string; title: string };
export type RunSettings = {
  seed: number;
  horizon: number;
  selected: Strategy[];
  observations?: string;
  useScenarioObservations: boolean;
};

export function RunView({
  scenario,
  choices,
  scenarioKey,
  hasScenarioObservations,
  choose,
  start,
  running,
  error,
  issues,
  bundle,
  replayKey,
  openResults,
}: {
  scenario: Scenario;
  choices: Choice[];
  scenarioKey: string;
  hasScenarioObservations: boolean;
  choose: (key: string) => void;
  start: (settings: RunSettings) => void;
  running: boolean;
  error: string;
  issues: Issue[];
  bundle?: RunBundle;
  replayKey?: string;
  openResults: () => void;
}) {
  const [seed, setSeed] = useState(String(scenario.seed));
  const [horizon, setHorizon] = useState(String(scenario.horizon_minutes));
  const [selected, setSelected] = useState<Strategy[]>([...strategies]);
  const [observations, setObservations] = useState<string>();
  const [fileError, setFileError] = useState("");
  const [readingObservations, setReadingObservations] = useState(false);
  const [useScenarioObservations, setUseScenarioObservations] = useState(true);
  const observationInput = useRef<HTMLInputElement>(null);
  const agentSelected = selected.includes("agent-assisted");
  const hasObservationFile = observations !== undefined;
  const canRun =
    !running &&
    !!selected.length &&
    (!agentSelected || (!fileError && !readingObservations));
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!canRun) return;
    start({
      seed: Number(seed),
      horizon: Number(horizon),
      selected: strategies.filter((strategy) => selected.includes(strategy)),
      observations: agentSelected ? observations : undefined,
      useScenarioObservations:
        hasScenarioObservations && useScenarioObservations,
    });
  };
  return (
    <div className="split">
      <section className="panel runControls" aria-labelledby="setup-title">
        <div className="panelHeader">
          <h2 id="setup-title">Run settings</h2>
        </div>
        <form onSubmit={submit}>
          <label>
            Scenario
            <select
              value={scenarioKey}
              onChange={(event) => choose(event.target.value)}
              disabled={running}
            >
              {choices.map((item) => (
                <option key={item.key} value={item.key}>
                  {item.title}
                </option>
              ))}
            </select>
          </label>
          <div className="formGrid">
            <label>
              Seed
              <input
                type="number"
                min={0}
                max={2147483647}
                value={seed}
                onChange={(event) => setSeed(event.target.value)}
                required
                disabled={running}
              />
            </label>
            <label>
              Horizon (min)
              <input
                type="number"
                min={1}
                max={1440}
                value={horizon}
                onChange={(event) => setHorizon(event.target.value)}
                required
                disabled={running}
              />
            </label>
          </div>
          <fieldset>
            <legend>Strategies</legend>
            {strategies.map((strategy) => (
              <label className="checkCard" key={strategy}>
                <input
                  type="checkbox"
                  checked={selected.includes(strategy)}
                  disabled={running}
                  onChange={(event) =>
                    setSelected((current) =>
                      event.target.checked
                        ? [...current, strategy]
                        : current.filter((item) => item !== strategy),
                    )
                  }
                />
                <span>
                  <strong>{strategyLabels[strategy]}</strong>
                  <small>{strategyNotes[strategy]}</small>
                </span>
              </label>
            ))}
          </fieldset>
          {agentSelected && fileError && (
            <p role="alert" className="fieldIssue">
              {fileError}
            </p>
          )}
          {agentSelected && (
            <details className="advanced">
              <summary>Advanced</summary>
              <p className="muted">
                Agent mode: offline fixture. Import synthetic observations to
                use custom evidence.
              </p>
              {hasScenarioObservations && !hasObservationFile && (
                <label className="checkboxField">
                  <input
                    type="checkbox"
                    checked={useScenarioObservations}
                    disabled={running}
                    onChange={(event) =>
                      setUseScenarioObservations(event.target.checked)
                    }
                  />{" "}
                  Use scenario observations
                </label>
              )}
              <label>
                Observations JSON
                <input
                  type="file"
                  ref={observationInput}
                  accept=".json,application/json"
                  disabled={running}
                  onChange={async (event) => {
                    const input = event.target;
                    const file = input.files?.[0];
                    setFileError("");
                    setObservations(undefined);
                    setReadingObservations(false);
                    if (!file) return;
                    if (file.size > 64 * 1024) {
                      setFileError("Observations must be 64 KiB or smaller.");
                      return;
                    }
                    setReadingObservations(true);
                    try {
                      const text = await readUtf8Json(file);
                      if (input.files?.[0] === file) setObservations(text);
                    } catch (problem) {
                      if (input.files?.[0] === file)
                        setFileError(
                          problem instanceof Error
                            ? problem.message
                            : "The observation file could not be read.",
                        );
                    } finally {
                      if (input.files?.[0] === file)
                        setReadingObservations(false);
                    }
                  }}
                />
              </label>
              {(hasObservationFile || fileError) && (
                <button
                  type="button"
                  className="quiet"
                  disabled={running}
                  onClick={() => {
                    if (observationInput.current)
                      observationInput.current.value = "";
                    setObservations(undefined);
                    setFileError("");
                  }}
                >
                  Clear observation file
                </button>
              )}
            </details>
          )}
          <button className="primary full" disabled={!canRun}>
            {running
              ? "Running simulation…"
              : selected.length > 1
                ? "Compare strategies"
                : "Run simulation"}
          </button>
        </form>
      </section>
      <div className="stack">
        {error && (
          <p className="notice" role="alert">
            {error}
          </p>
        )}
        <Issues issues={issues} />
        {running && (
          <p className="notice" role="status">
            <strong>Simulation running.</strong> The local engine is evaluating
            the selected strategies.
          </p>
        )}
        {bundle ? (
          <Replay key={replayKey} bundle={bundle} openResults={openResults} />
        ) : (
          <section className="panel graphPanel" aria-labelledby="run-network">
            <div className="panelHeader">
              <div>
                <h2 id="run-network">Road network</h2>
                <p className="muted">
                  {scenario.title} · {scenario.edges.length} directed roads
                </p>
              </div>
            </div>
            <RoadGraph scenario={scenario} />
            <div className="emptyInline">
              Run the simulation to replay incidents, closures and assignments
              here.
            </div>
          </section>
        )}
      </div>
    </div>
  );
}

export function Replay({
  bundle,
  openResults,
  initialStrategy,
  newRun,
}: {
  bundle: RunBundle;
  openResults: () => void;
  initialStrategy?: Strategy;
  newRun?: () => void;
}) {
  const available = strategies.filter((strategy) => bundle.runs[strategy]);
  const [strategy, setStrategy] = useState(initialStrategy ?? available[0]);
  const [minute, setMinute] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [incident, selectIncident] = useState("");
  const run = bundle.runs[strategy] ?? bundle.runs[available[0]]!;
  const { scenario } = bundle;
  useEffect(() => {
    if (!playing || minute >= scenario.horizon_minutes) return;
    const next =
      run.timeline.find(
        (event) =>
          event.minute > minute &&
          !["optimizer_decision", "agent_decision"].includes(event.type),
      )?.minute ?? scenario.horizon_minutes;
    const timer = window.setTimeout(() => {
      setMinute(next);
      if (next === scenario.horizon_minutes) setPlaying(false);
    }, 550);
    return () => window.clearTimeout(timer);
  }, [playing, minute, run, scenario.horizon_minutes]);
  const closed = useMemo(() => closedAt(run.timeline, minute), [run, minute]);
  const events = run.timeline.filter(
    (event) =>
      event.minute <= minute &&
      !["optimizer_decision", "agent_decision"].includes(event.type),
  );
  const incidentEvents = events.filter(
    (event) => event.details.incident_id === incident,
  );
  const latest = incidentEvents.at(-1);
  const inactive =
    latest?.type === "assignment_interrupted" ||
    latest?.type === "incident_unserved";
  const assignment = inactive
    ? undefined
    : incidentEvents
        .filter((event) => event.type === "assignment_started")
        .at(-1);
  const selectedIncident = scenario.incidents.find(
    (item) => item.id === incident,
  );
  let incidentStatus = "No assignment at this minute";
  if (latest?.type === "assignment_completed")
    incidentStatus = `Served at ${minuteLabel(latest.minute)}`;
  else if (latest?.type === "incident_unserved")
    incidentStatus = `Unserved · ${words(latest.details.reason ?? "unknown reason")}`;
  else if (latest?.type === "assignment_interrupted")
    incidentStatus = `Interrupted at ${minuteLabel(latest.minute)} · ${words(latest.details.reason ?? "unknown reason")}`;
  else if (assignment)
    incidentStatus = `${prettyId(assignment.details.team_id ?? "")} assigned at ${minuteLabel(assignment.minute)}`;
  const visibleEvents = events.filter(
    (event) =>
      !incident ||
      !event.details.incident_id ||
      event.details.incident_id === incident,
  );
  return (
    <section className="panel graphPanel replay" aria-labelledby="replay-title">
      <div className="panelHeader">
        <div>
          <h2 id="replay-title">Simulation replay</h2>
          <p className="muted">
            {scenario.title} · seed {scenario.seed}
          </p>
        </div>
        <div className="replayActions">
          {newRun && (
            <button className="secondary" onClick={newRun}>
              New run
            </button>
          )}
          <button className="secondary" onClick={openResults}>
            View results <span aria-hidden="true">→</span>
          </button>
        </div>
      </div>
      <div className="replaySelect">
        <label>
          Replay strategy
          <select
            value={strategy}
            onChange={(event) => {
              setStrategy(event.target.value as Strategy);
              setPlaying(false);
              setMinute(0);
            }}
          >
            {available.map((key) => (
              <option key={key} value={key}>
                {strategyLabels[key]}
              </option>
            ))}
          </select>
        </label>
        <label>
          Inspect incident
          <select
            value={incident}
            onChange={(event) => selectIncident(event.target.value)}
          >
            <option value="">All incidents</option>
            {scenario.incidents.map((item) => (
              <option value={item.id} key={item.id}>
                {prettyId(item.id)}
              </option>
            ))}
          </select>
        </label>
      </div>
      <RoadGraph
        scenario={scenario}
        closed={closed}
        selectedNode={selectedIncident?.node_id}
        approach={assignment?.details.approach_edges}
        onward={assignment?.details.onward_edges}
      />
      <div className="transport">
        <button
          className="secondary"
          onClick={() => {
            if (minute >= scenario.horizon_minutes) setMinute(0);
            setPlaying(!playing);
          }}
        >
          {playing ? "Pause replay" : "Play replay"}
        </button>
        <label className="srOnly" htmlFor="playhead">
          Simulation minute
        </label>
        <input
          id="playhead"
          type="range"
          min={0}
          max={scenario.horizon_minutes}
          value={minute}
          onChange={(event) => {
            setPlaying(false);
            setMinute(Number(event.target.value));
          }}
        />
        <output htmlFor="playhead">
          {minute} / {scenario.horizon_minutes} min
        </output>
      </div>
      {selectedIncident && (
        <p className="incidentNote">
          <strong>{prettyId(selectedIncident.id)}</strong> · {incidentStatus}
        </p>
      )}
      <div className="timeline">
        <h3>Timeline</h3>
        {!visibleEvents.length && (
          <p className="muted">No events at this point in the replay.</p>
        )}
        <ol>
          {visibleEvents
            .slice(-8)
            .reverse()
            .map((event, index) => (
              <li key={`${event.minute}-${index}`}>
                <time>{event.minute} min</time>
                <span>{describeEvent(event)}</span>
              </li>
            ))}
        </ol>
      </div>
    </section>
  );
}
