"use client";

import { useState } from "react";
import {
  prettyId,
  type Issue,
  type Observations,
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
  incompatibleEvidence,
  busy,
  save,
  cancel,
}: {
  draft: Scenario;
  change: (draft: Scenario) => void;
  issues: Issue[];
  incompatibleEvidence: Observations["observations"];
  busy: boolean;
  save: (scenario: Scenario, dropIncompatibleEvidence: boolean) => void;
  cancel: () => void;
}) {
  const [incident, selectIncident] = useState(0);
  const [team, selectTeam] = useState(0);
  const [facility, selectFacility] = useState(0);
  const [eventType, setEventType] = useState<ScenarioEvent["type"]>("road_status");
  const [eventMinute, setEventMinute] = useState(20);
  const [edge, setEdge] = useState(draft.edges[0]?.id ?? "");
  const [destination, setDestination] = useState(draft.facilities[0]?.id ?? "");
  const [closure, setClosure] = useState(true);
  const [capacity, setCapacity] = useState(0);
  const [affectedTeam, setAffectedTeam] = useState(draft.teams[0]?.id ?? "");
  const [teamAvailable, setTeamAvailable] = useState(false);
  const [editingEvent, setEditingEvent] = useState<string>();
  const [pendingEvent, setPendingEvent] = useState(false);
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
      : eventType === "team_availability"
      ? !!affectedTeam
      : !!destination &&
        Number.isInteger(capacity) &&
        capacity >= 0 &&
        capacity <= 1000);
  const hasPendingEvent = !!editingEvent || pendingEvent;
  const withEvent = (): Scenario => {
    const id = editingEvent ?? `change-${crypto.randomUUID().slice(0, 8)}`;
    const event: ScenarioEvent =
      eventType === "road_status"
        ? {
            id,
            minute: eventMinute,
            type: eventType,
            edge_id: edge,
            closed: closure,
          }
        : eventType === "facility_capacity"
        ? {
            id,
            minute: eventMinute,
            type: eventType,
            facility_id: destination,
            capacity,
          }
        : {
            id,
            minute: eventMinute,
            type: eventType,
            team_id: affectedTeam,
            available: teamAvailable,
          };
    const events = editingEvent
      ? draft.events.map((item) => (item.id === editingEvent ? event : item))
      : [...draft.events, event];
    return { ...draft, events };
  };
  const clearPendingEvent = () => {
    setEditingEvent(undefined);
    setPendingEvent(false);
  };
  const add = () => {
    change(withEvent());
    clearPendingEvent();
  };
  const edit = (event: ScenarioEvent) => {
    setEditingEvent(event.id);
    setEventType(event.type);
    setEventMinute(event.minute);
    if (event.type === "road_status") {
      setEdge(event.edge_id);
      setClosure(event.closed);
    } else if (event.type === "facility_capacity") {
      setDestination(event.facility_id);
      setCapacity(event.capacity);
    } else {
      setAffectedTeam(event.team_id);
      setTeamAvailable(event.available);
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
          if (hasPendingEvent && !validEvent) return;
          const button = (event.nativeEvent as SubmitEvent).submitter;
          save(hasPendingEvent ? withEvent() : draft, button?.getAttribute("value") === "drop-incompatible-evidence");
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
          <div className="formGrid" onChange={() => setPendingEvent(true)}>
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
                <option value="team_availability">Team availability</option>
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
            ) : eventType === "facility_capacity" ? (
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
            ) : (
              <>
                <label>
                  Affected team
                  <select value={affectedTeam} onChange={(event) => setAffectedTeam(event.target.value)}>
                    {draft.teams.map((item) => (
                      <option key={item.id} value={item.id}>{prettyId(item.id)}</option>
                    ))}
                  </select>
                </label>
                <label className="checkboxField">
                  <input type="checkbox" checked={teamAvailable}
                    onChange={(event) => setTeamAvailable(event.target.checked)} />{" "}
                  Available after event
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
          {hasPendingEvent && (
            <button
              type="button"
              className="quiet"
              onClick={clearPendingEvent}
            >
              {editingEvent ? "Cancel event edit" : "Discard pending event"}
            </button>
          )}
          {hasPendingEvent && !validEvent && (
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
                  <button className="quiet" type="button"
                    aria-label={`Edit event ${event.id}`} onClick={() => edit(event)}>
                    Edit
                  </button>
                  <button
                    className="quiet"
                    type="button"
                    aria-label={`Remove event ${event.id}`}
                    onClick={() => {
                      if (editingEvent === event.id) clearPendingEvent();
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
        {incompatibleEvidence.length > 0 && (
          <div className="notice" role="alert">
            <strong>Some observations fall outside their incident window</strong>
            <p>Adjust the arrival times or remove these observations from the new variant.</p>
            <ul>
              {incompatibleEvidence.map((item) => (
                <li key={item.id}>{item.id} · {prettyId(item.incident_id)} · minute {item.minute}</li>
              ))}
            </ul>
          </div>
        )}
        <button
          className="primary"
          disabled={busy || (hasPendingEvent && !validEvent)}
        >
          {busy ? "Validating…" : "Validate and save version"}
        </button>
        {incompatibleEvidence.length > 0 && (
          <button className="secondary" type="submit" value="drop-incompatible-evidence" disabled={busy || (hasPendingEvent && !validEvent)}>
            Save without incompatible observations
          </button>
        )}
      </form>
    </section>
  );
}
