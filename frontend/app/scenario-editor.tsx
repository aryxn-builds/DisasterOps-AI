"use client";

import { useState } from "react";
import {
  prettyId,
  type Issue,
  type Scenario,
  type ScenarioEvent,
  type Urgency,
} from "./model";

const numberField = (value: number) => (Number.isNaN(value) ? "" : value);

export function Issues({ issues }: { issues: Issue[] }) {
  if (!issues.length) return null;
  return (
    <div className="notice" role="alert">
      <strong>Check these fields</strong>
      <ul>
        {issues.map((issue, index) => (
          <li key={index}>
            <code>{issue.loc.length ? issue.loc.join(".") : "Document"}</code>{" "}
            {issue.msg}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function describeChange(event: ScenarioEvent) {
  if (event.type === "road_status")
    return `${prettyId(event.edge_id)} ${event.closed ? "closes" : "reopens"}`;
  if (event.type === "facility_capacity")
    return `${prettyId(event.facility_id)} capacity changes to ${event.capacity}`;
  return `${prettyId(event.team_id)} becomes ${event.available ? "available" : "unavailable"}`;
}

export function ScenarioEditor({
  draft,
  change,
  issues,
  busy,
  save,
  cancel,
}: {
  draft: Scenario;
  change: (draft: Scenario) => void;
  issues: Issue[];
  busy: boolean;
  save: (scenario: Scenario) => void;
  cancel: () => void;
}) {
  const [incident, selectIncident] = useState(0);
  const [team, selectTeam] = useState(0);
  const [facility, selectFacility] = useState(0);
  const [eventType, setEventType] = useState<
    "road_status" | "facility_capacity"
  >("road_status");
  const [eventMinute, setEventMinute] = useState(20);
  const [edge, setEdge] = useState(draft.edges[0]?.id ?? "");
  const [destination, setDestination] = useState(draft.facilities[0]?.id ?? "");
  const [closure, setClosure] = useState(true);
  const [capacity, setCapacity] = useState(0);
  const [editingEvent, setEditingEvent] = useState<string>();
  const field = (path: (string | number)[]) =>
    issues.find((item) => item.loc.join(".") === path.join("."))?.msg;
  const incidentRow = draft.incidents[incident],
    teamRow = draft.teams[team],
    facilityRow = draft.facilities[facility];
  const validEvent =
    Number.isInteger(eventMinute) &&
    eventMinute >= 0 &&
    eventMinute <= draft.horizon_minutes &&
    (eventType === "road_status"
      ? !!edge
      : !!destination &&
        Number.isInteger(capacity) &&
        capacity >= 0 &&
        capacity <= 1000);
  const withEvent = (id: string): Scenario => {
    const event: ScenarioEvent =
      eventType === "road_status"
        ? {
            id,
            minute: eventMinute,
            type: eventType,
            edge_id: edge,
            closed: closure,
          }
        : {
            id,
            minute: eventMinute,
            type: eventType,
            facility_id: destination,
            capacity,
          };
    const events = editingEvent
      ? draft.events.map((item) => (item.id === editingEvent ? event : item))
      : [...draft.events, event];
    return { ...draft, events };
  };
  const add = () => {
    change(
      withEvent(editingEvent ?? `change-${crypto.randomUUID().slice(0, 8)}`),
    );
    setEditingEvent(undefined);
  };
  const edit = (event: ScenarioEvent) => {
    if (event.type === "team_availability") return;
    setEditingEvent(event.id);
    setEventType(event.type);
    setEventMinute(event.minute);
    if (event.type === "road_status") {
      setEdge(event.edge_id);
      setClosure(event.closed);
    } else {
      setDestination(event.facility_id);
      setCapacity(event.capacity);
    }
  };
  return (
    <section className="panel editor" aria-labelledby="editor-title">
      <div className="panelHeader">
        <h2 id="editor-title">Edit variant</h2>
        <button className="quiet" onClick={cancel}>
          Cancel
        </button>
      </div>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          if (editingEvent && !validEvent) return;
          save(editingEvent ? withEvent(editingEvent) : draft);
        }}
      >
        <label>
          Variant name
          <input
            autoFocus
            required
            maxLength={100}
            value={draft.title}
            onChange={(event) =>
              change({ ...draft, title: event.target.value })
            }
          />
          {field(["title"]) && (
            <small className="fieldIssue">{field(["title"])}</small>
          )}
        </label>
        {incidentRow && (
          <fieldset>
            <legend>Incident conditions</legend>
            <div className="formGrid">
              <label>
                Incident
                <select
                  value={incident}
                  onChange={(event) =>
                    selectIncident(Number(event.target.value))
                  }
                >
                  {draft.incidents.map((item, index) => (
                    <option key={item.id} value={index}>
                      {prettyId(item.id)}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Arrival minute
                <input
                  type="number"
                  required
                  min={0}
                  max={draft.horizon_minutes}
                  value={numberField(incidentRow.arrival_minute)}
                  onChange={(event) =>
                    change({
                      ...draft,
                      incidents: draft.incidents.map((item, i) =>
                        i === incident
                          ? {
                              ...item,
                              arrival_minute: event.target.valueAsNumber,
                            }
                          : item,
                      ),
                    })
                  }
                />
                {field(["incidents", incident, "arrival_minute"]) && (
                  <small className="fieldIssue">
                    {field(["incidents", incident, "arrival_minute"])}
                  </small>
                )}
              </label>
              <label>
                Demand
                <input
                  type="number"
                  required
                  min={1}
                  max={1000}
                  value={numberField(incidentRow.demand)}
                  onChange={(event) =>
                    change({
                      ...draft,
                      incidents: draft.incidents.map((item, i) =>
                        i === incident
                          ? { ...item, demand: event.target.valueAsNumber }
                          : item,
                      ),
                    })
                  }
                />
              </label>
              <label>
                Urgency
                <select
                  value={incidentRow.urgency}
                  onChange={(event) =>
                    change({
                      ...draft,
                      incidents: draft.incidents.map((item, i) =>
                        i === incident
                          ? { ...item, urgency: event.target.value as Urgency }
                          : item,
                      ),
                    })
                  }
                >
                  <option value="routine">Routine</option>
                  <option value="urgent">Urgent</option>
                  <option value="critical">Critical</option>
                </select>
              </label>
            </div>
          </fieldset>
        )}
        <fieldset>
          <legend>Resources</legend>
          <div className="formGrid">
            {teamRow && (
              <>
                <label>
                  Team
                  <select
                    value={team}
                    onChange={(event) => selectTeam(Number(event.target.value))}
                  >
                    {draft.teams.map((item, index) => (
                      <option key={item.id} value={index}>
                        {prettyId(item.id)}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="checkboxField">
                  <input
                    type="checkbox"
                    checked={teamRow.available}
                    onChange={(event) =>
                      change({
                        ...draft,
                        teams: draft.teams.map((item, i) =>
                          i === team
                            ? { ...item, available: event.target.checked }
                            : item,
                        ),
                      })
                    }
                  />{" "}
                  Initially available
                </label>
              </>
            )}
            {facilityRow && (
              <>
                <label>
                  Facility
                  <select
                    value={facility}
                    onChange={(event) =>
                      selectFacility(Number(event.target.value))
                    }
                  >
                    {draft.facilities.map((item, index) => (
                      <option key={item.id} value={index}>
                        {prettyId(item.id)}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Initial capacity
                  <input
                    required
                    type="number"
                    min={0}
                    max={1000}
                    value={numberField(facilityRow.capacity)}
                    onChange={(event) =>
                      change({
                        ...draft,
                        facilities: draft.facilities.map((item, i) =>
                          i === facility
                            ? { ...item, capacity: event.target.valueAsNumber }
                            : item,
                        ),
                      })
                    }
                  />
                </label>
              </>
            )}
          </div>
        </fieldset>
        <fieldset>
          <legend>Timed events</legend>
          <div className="formGrid">
            <label>
              Event type
              <select
                value={eventType}
                onChange={(event) =>
                  setEventType(event.target.value as typeof eventType)
                }
              >
                <option value="road_status">Road status</option>
                <option value="facility_capacity">Facility capacity</option>
              </select>
            </label>
            <label>
              Event minute
              <input
                type="number"
                min={0}
                max={draft.horizon_minutes}
                value={numberField(eventMinute)}
                onChange={(event) => setEventMinute(event.target.valueAsNumber)}
              />
            </label>
            {eventType === "road_status" ? (
              <>
                <label>
                  Road
                  <select
                    value={edge}
                    onChange={(event) => setEdge(event.target.value)}
                  >
                    {draft.edges.map((item) => (
                      <option key={item.id} value={item.id}>
                        {prettyId(item.from_node)} → {prettyId(item.to_node)}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="checkboxField">
                  <input
                    type="checkbox"
                    checked={closure}
                    onChange={(event) => setClosure(event.target.checked)}
                  />{" "}
                  Close road
                </label>
              </>
            ) : (
              <>
                <label>
                  Affected facility
                  <select
                    value={destination}
                    onChange={(event) => setDestination(event.target.value)}
                  >
                    {draft.facilities.map((item) => (
                      <option key={item.id} value={item.id}>
                        {prettyId(item.id)}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  New capacity
                  <input
                    type="number"
                    min={0}
                    max={1000}
                    value={numberField(capacity)}
                    onChange={(event) =>
                      setCapacity(event.target.valueAsNumber)
                    }
                  />
                </label>
              </>
            )}
          </div>
          <button
            className="secondary"
            type="button"
            onClick={add}
            disabled={!validEvent || busy}
          >
            {editingEvent ? "Update timed event" : "Add timed event"}
          </button>
          {editingEvent && (
            <button
              type="button"
              className="quiet"
              onClick={() => setEditingEvent(undefined)}
            >
              Cancel event edit
            </button>
          )}
          {editingEvent && !validEvent && (
            <p className="fieldIssue" role="alert">
              Enter a valid timed event or cancel the edit before saving.
            </p>
          )}
          <ul className="eventEditor">
            {draft.events.map((event, index) => (
              <li key={event.id}>
                <span>
                  {event.minute} min · {describeChange(event)}
                  {issues
                    .filter(
                      (item) =>
                        item.loc[0] === "events" && item.loc[1] === index,
                    )
                    .map((item) => (
                      <small className="fieldIssue" key={item.type}>
                        {item.msg}
                      </small>
                    ))}
                </span>
                <span className="rowActions">
                  {event.type !== "team_availability" && (
                    <button
                      className="quiet"
                      type="button"
                      aria-label={`Edit event ${event.id}`}
                      onClick={() => edit(event)}
                    >
                      Edit
                    </button>
                  )}
                  <button
                    className="quiet"
                    type="button"
                    aria-label={`Remove event ${event.id}`}
                    onClick={() => {
                      if (editingEvent === event.id) setEditingEvent(undefined);
                      change({
                        ...draft,
                        events: draft.events.filter(
                          (item) => item.id !== event.id,
                        ),
                      });
                    }}
                  >
                    Remove
                  </button>
                </span>
              </li>
            ))}
          </ul>
        </fieldset>
        <Issues issues={issues} />
        <button
          className="primary"
          disabled={busy || (!!editingEvent && !validEvent)}
        >
          {busy ? "Validating…" : "Validate and save version"}
        </button>
      </form>
    </section>
  );
}
