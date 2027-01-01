from collections import Counter
from dataclasses import dataclass

from .planning import PlanningSnapshot, TripCandidate
from .routing import Route


@dataclass(frozen=True)
class CandidateIssue:
    code: str
    incident_id: str


def _valid_route(
    snapshot: PlanningSnapshot, route: Route, start: str, end: str
) -> bool:
    node = start
    minutes = 0
    for proposed_edge in route.edges:
        edge = snapshot.edges.get(proposed_edge.id)
        if (
            edge is None
            or edge != proposed_edge
            or edge.id in snapshot.closed
            or edge.from_node != node
        ):
            return False
        minutes += edge.travel_minutes
        node = edge.to_node
    return node == end and minutes == route.minutes


def validate_candidates(
    snapshot: PlanningSnapshot, candidates: tuple[TripCandidate, ...]
) -> tuple[CandidateIssue, ...]:
    """Check the entire batch against scheduler state, without using the solver or its option list."""
    issues = []
    assigned_incidents: set[str] = set()
    assigned_teams: set[str] = set()
    reserved: Counter[str] = Counter()
    for candidate in candidates:
        incident = snapshot.pending.get(candidate.incident_id)
        team = snapshot.teams.get(candidate.team_id)
        facility = snapshot.facilities.get(candidate.facility_id)
        if incident is None or team is None or facility is None:
            issues.append(CandidateIssue("unknown_reference", candidate.incident_id))
            continue
        if incident.id in assigned_incidents:
            issues.append(CandidateIssue("duplicate_incident", incident.id))
        if team.config.id in assigned_teams:
            issues.append(CandidateIssue("duplicate_team", incident.id))
        assigned_incidents.add(incident.id)
        assigned_teams.add(team.config.id)
        if not team.available or team.config.id in snapshot.busy:
            issues.append(CandidateIssue("team_unavailable", incident.id))
        if incident.required_capability not in team.config.capabilities:
            issues.append(CandidateIssue("ineligible_team", incident.id))
        if incident.care_level not in facility.config.care_levels:
            issues.append(CandidateIssue("ineligible_facility", incident.id))

        reserved[facility.config.id] += incident.demand
        if reserved[facility.config.id] > facility.remaining:
            issues.append(CandidateIssue("facility_capacity", incident.id))
        if not _valid_route(
            snapshot, candidate.approach, team.node_id, incident.node_id
        ):
            issues.append(CandidateIssue("invalid_approach", incident.id))
        if not _valid_route(
            snapshot, candidate.onward, incident.node_id, facility.config.node_id
        ):
            issues.append(CandidateIssue("invalid_onward", incident.id))
        if candidate.approach.minutes + candidate.onward.minutes > snapshot.time_left:
            issues.append(CandidateIssue("horizon", incident.id))
    return tuple(issues)
