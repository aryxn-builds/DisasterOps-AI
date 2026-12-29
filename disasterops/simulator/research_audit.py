from dataclasses import dataclass
from math import ceil
from statistics import median

from .candidate_validation import validate_candidates
from .engine import RunResult
from .planning import FacilityState, PlanningSnapshot, TeamState, TripCandidate
from .routing import Route
from .schema import Scenario


@dataclass(frozen=True)
class AuditIssue:
    minute: int
    incident_id: str
    code: str


@dataclass(frozen=True)
class AssignmentAudit:
    assigned_team_minutes: int
    available_team_minutes: int
    issues: tuple[AuditIssue, ...]


@dataclass
class RecordedTrip:
    candidate: TripCandidate
    assigned_minute: int
    reached_minute: int
    complete_minute: int
    reached: bool = False


def audit_assignments(scenario: Scenario, result: RunResult) -> AssignmentAudit:
    """Validate applied assignments using the recorded timeline and its original inputs."""
    teams = {
        item.id: TeamState(item, item.node_id, item.available)
        for item in scenario.teams
    }
    facilities = {
        item.id: FacilityState(item, item.capacity) for item in scenario.facilities
    }
    edges = {item.id: item for item in scenario.edges}
    incidents = {item.id: item for item in scenario.incidents}
    events = {item.id: item for item in scenario.events}
    pending = {}
    active: dict[str, RecordedTrip] = {}
    applied_events: set[str] = set()
    arrivals: set[str] = set()
    first_responses: dict[str, int] = {}
    completions: dict[str, RecordedTrip] = {}
    unserved: dict[str, str] = {}
    closed: set[str] = set()
    issues: list[AuditIssue] = []
    previous = assigned_minutes = available_minutes = 0

    for event in result.timeline:
        minute, kind, details = event.minute, event.type, event.details
        incident_id = details.get("incident_id", "")
        if not previous <= minute <= scenario.horizon_minutes:
            issues.append(AuditIssue(minute, incident_id, "invalid_timeline_minute"))
            continue
        elapsed = minute - previous
        assigned_minutes += elapsed * len(active)
        available_minutes += elapsed * sum(team.available for team in teams.values())
        previous = minute

        if kind == "scenario_event":
            recorded = details["event"]
            change = events.get(recorded["id"])
            if (
                change is None
                or change.id in applied_events
                or change.minute != minute
                or recorded != change.model_dump()
            ):
                issues.append(AuditIssue(minute, "", "invalid_scenario_event"))
                continue
            applied_events.add(change.id)
            if change.type == "road_status":
                if change.closed:
                    closed.add(change.edge_id)
                else:
                    closed.discard(change.edge_id)
            elif change.type == "facility_capacity":
                facilities[change.facility_id].capacity = change.capacity
            else:
                teams[change.team_id].available = change.available
        elif kind == "incident_arrived":
            incident = incidents.get(incident_id)
            if (
                incident is None
                or incident.id in arrivals
                or incident.arrival_minute != minute
            ):
                issues.append(
                    AuditIssue(minute, incident_id, "invalid_incident_arrival")
                )
                continue
            arrivals.add(incident.id)
            pending[incident.id] = incident
        elif kind == "assignment_started":
            incident_id, team_id, facility_id = (
                details["incident_id"],
                details["team_id"],
                details["facility_id"],
            )
            try:
                approach = tuple(
                    edges[edge_id] for edge_id in details["approach_edges"]
                )
                onward = tuple(edges[edge_id] for edge_id in details["onward_edges"])
            except KeyError:
                issues.append(AuditIssue(minute, incident_id, "unknown_edge"))
                approach = onward = ()
            reached, completed = details["reached_minute"], details["complete_minute"]
            snapshot = PlanningSnapshot(
                minute,
                scenario.horizon_minutes,
                scenario.seed,
                pending,
                teams,
                facilities,
                frozenset(active),
                edges,
                frozenset(closed),
            )
            candidate = TripCandidate(
                incident_id,
                team_id,
                facility_id,
                Route(reached - minute, approach),
                Route(completed - reached, onward),
            )
            issues.extend(
                AuditIssue(minute, issue.incident_id, issue.code)
                for issue in validate_candidates(snapshot, (candidate,))
            )
            if (
                incident_id in pending
                and team_id in teams
                and facility_id in facilities
                and team_id not in active
            ):
                facilities[facility_id].reserved += pending.pop(incident_id).demand
                active[team_id] = RecordedTrip(candidate, minute, reached, completed)
        elif kind in {
            "incident_reached",
            "assignment_completed",
            "assignment_interrupted",
        }:
            team_id, facility_id = details["team_id"], details["facility_id"]
            trip = active.get(team_id)
            if trip is None or (
                trip.candidate.incident_id,
                trip.candidate.facility_id,
            ) != (incident_id, facility_id):
                issues.append(
                    AuditIssue(minute, incident_id, "unmatched_assignment_event")
                )
                continue
            if kind == "incident_reached":
                if trip.reached or minute != trip.reached_minute:
                    issues.append(
                        AuditIssue(minute, incident_id, "invalid_response_minute")
                    )
                trip.reached = True
                first_responses.setdefault(incident_id, minute)
                continue
            del active[team_id]
            incident, facility = incidents[incident_id], facilities[facility_id]
            facility.reserved -= incident.demand
            if kind == "assignment_completed":
                if minute != trip.complete_minute or not trip.reached:
                    issues.append(
                        AuditIssue(minute, incident_id, "invalid_completion_minute")
                    )
                facility.occupied += incident.demand
                teams[team_id].node_id = facility.config.node_id
                completions[incident_id] = trip
            else:
                if minute >= trip.complete_minute or (
                    minute >= trip.reached_minute and not trip.reached
                ):
                    issues.append(
                        AuditIssue(minute, incident_id, "invalid_interruption_minute")
                    )
                pending[incident_id] = incident
                teams[team_id].node_id = details["node_id"]
        elif kind == "incident_unserved":
            if minute != scenario.horizon_minutes or incident_id not in pending:
                issues.append(AuditIssue(minute, incident_id, "invalid_unserved_event"))
                continue
            del pending[incident_id]
            unserved[incident_id] = details["reason"]

    tail = scenario.horizon_minutes - previous
    assigned_minutes += tail * len(active)
    available_minutes += tail * sum(team.available for team in teams.values())
    issues.extend(
        AuditIssue(
            scenario.horizon_minutes,
            trip.candidate.incident_id,
            "unfinished_assignment",
        )
        for trip in active.values()
    )
    issues.extend(
        AuditIssue(events[event_id].minute, "", "missing_scenario_event")
        for event_id in sorted(events.keys() - applied_events)
    )
    seen_outcomes: set[str] = set()
    for outcome in result.incidents:
        identifier = outcome.incident_id
        incident = incidents.get(identifier)
        response = first_responses.get(identifier)
        trip = completions.get(identifier)
        valid = (
            incident is not None
            and identifier in arrivals
            and identifier not in seen_outcomes
            and (outcome.arrival_minute, outcome.urgency, outcome.demand)
            == (incident.arrival_minute, incident.urgency, incident.demand)
            and outcome.first_response_minute == response
            and outcome.response_delay_minutes
            == (response - incident.arrival_minute if response is not None else None)
        )
        if trip is not None:
            candidate = trip.candidate
            valid = (
                valid
                and outcome.status == "served"
                and (
                    outcome.team_id,
                    outcome.facility_id,
                    outcome.assigned_minute,
                    outcome.reached_minute,
                    outcome.complete_minute,
                    outcome.approach_edges,
                    outcome.onward_edges,
                )
                == (
                    candidate.team_id,
                    candidate.facility_id,
                    trip.assigned_minute,
                    trip.reached_minute,
                    trip.complete_minute,
                    candidate.approach.edge_ids,
                    candidate.onward.edge_ids,
                )
            )
        else:
            valid = (
                valid
                and outcome.status == "unserved"
                and identifier in unserved
                and outcome.reason == unserved[identifier]
            )
        if not valid:
            issues.append(
                AuditIssue(
                    scenario.horizon_minutes, identifier, "outcome_trace_mismatch"
                )
            )
        seen_outcomes.add(identifier)
    issues.extend(
        AuditIssue(scenario.horizon_minutes, identifier, "missing_incident_outcome")
        for identifier in sorted(incidents.keys() - seen_outcomes)
    )
    summary = result.summary
    delays = sorted(
        first_responses[key] - incidents[key].arrival_minute
        for key in completions
        if key in first_responses
    )
    if (
        (summary.total_incidents, summary.served_incidents, summary.unserved_incidents)
        != (len(incidents), len(completions), len(unserved))
        or summary.eligible_demand
        != sum(incident.demand for incident in incidents.values())
        or summary.served_demand != sum(incidents[key].demand for key in completions)
        or summary.median_response_minutes != (median(delays) if delays else None)
        or summary.p90_response_minutes
        != (delays[ceil(0.9 * len(delays)) - 1] if delays else None)
    ):
        issues.append(
            AuditIssue(scenario.horizon_minutes, "", "summary_trace_mismatch")
        )
    return AssignmentAudit(assigned_minutes, available_minutes, tuple(issues))
