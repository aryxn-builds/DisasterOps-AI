from collections import defaultdict
from dataclasses import dataclass
from math import ceil
from statistics import median
from typing import Literal

from .routing import RoadNetwork, Route
from .schema import (
    Facility,
    Incident,
    RoadStatusEvent,
    Scenario,
    Team,
    TeamAvailabilityEvent,
)

STRATEGY = "nearest-reachable"
BASELINE_VERSION = 1
URGENCY = {"critical": 0, "urgent": 1, "routine": 2}
UnservedReason = Literal[
    "no_capable_team",
    "teams_unavailable",
    "no_suitable_facility",
    "facility_capacity",
    "incident_unreachable",
    "facility_unreachable",
    "horizon",
]


@dataclass
class TeamState:
    config: Team
    node_id: str
    available: bool


@dataclass
class FacilityState:
    config: Facility
    capacity: int
    reserved: int = 0
    occupied: int = 0

    @property
    def remaining(self) -> int:
        return max(0, self.capacity - self.occupied - self.reserved)


@dataclass(frozen=True)
class Assignment:
    incident: Incident
    team_id: str
    facility_id: str
    start_node: str
    assigned_minute: int
    approach: Route
    onward: Route

    @property
    def reached_minute(self) -> int:
        return self.assigned_minute + self.approach.minutes

    @property
    def complete_minute(self) -> int:
        return self.reached_minute + self.onward.minutes

    def progress(self, minute: int) -> tuple[str, tuple[str, ...]]:
        """Return the last fully reached node and the remaining edge IDs."""
        node = self.start_node
        edge_end = self.assigned_minute
        edges = self.approach.edges + self.onward.edges
        for index, edge in enumerate(edges):
            edge_end += edge.travel_minutes
            if edge_end > minute:
                return node, tuple(remaining.id for remaining in edges[index:])
            node = edge.to_node
        return node, ()


@dataclass(frozen=True)
class TimelineEvent:
    minute: int
    type: str
    details: dict


@dataclass(frozen=True)
class IncidentOutcome:
    incident_id: str
    arrival_minute: int
    urgency: str
    demand: int
    status: Literal["served", "unserved"]
    reason: UnservedReason | None = None
    team_id: str | None = None
    facility_id: str | None = None
    assigned_minute: int | None = None
    reached_minute: int | None = None
    complete_minute: int | None = None
    response_delay_minutes: int | None = None
    approach_edges: tuple[str, ...] = ()
    onward_edges: tuple[str, ...] = ()


@dataclass(frozen=True)
class RunSummary:
    total_incidents: int
    served_incidents: int
    unserved_incidents: int
    eligible_demand: int
    served_demand: int
    median_response_minutes: int | float | None
    p90_response_minutes: int | None


@dataclass(frozen=True)
class RunResult:
    summary: RunSummary
    incidents: tuple[IncidentOutcome, ...]
    timeline: tuple[TimelineEvent, ...]


class Simulation:
    def __init__(self, scenario: Scenario):
        self.scenario = scenario
        self.roads = RoadNetwork(scenario.nodes, scenario.edges)
        self.teams = {
            team.id: TeamState(team, team.node_id, team.available)
            for team in scenario.teams
        }
        self.facilities = {
            facility.id: FacilityState(facility, facility.capacity)
            for facility in scenario.facilities
        }
        self.arrivals = defaultdict(list)
        for incident in sorted(scenario.incidents, key=lambda incident: incident.id):
            self.arrivals[incident.arrival_minute].append(incident)
        self.changes = defaultdict(list)
        for event in sorted(scenario.events, key=lambda event: (event.type, event.id)):
            self.changes[event.minute].append(event)
        self.active: dict[str, Assignment] = {}
        self.pending: dict[str, Incident] = {}
        self.reasons: dict[str, UnservedReason] = {}
        self.outcomes: dict[str, IncidentOutcome] = {}
        self.timeline: list[TimelineEvent] = []
        self.minute = 0

    def _record(self, event_type: str, **details) -> None:
        self.timeline.append(TimelineEvent(self.minute, event_type, details))

    @staticmethod
    def _assignment_details(assignment: Assignment) -> dict:
        return {
            "incident_id": assignment.incident.id,
            "team_id": assignment.team_id,
            "facility_id": assignment.facility_id,
        }

    def _reach(self, assignment: Assignment) -> None:
        self._record("incident_reached", **self._assignment_details(assignment))

    def _complete(self, assignment: Assignment) -> None:
        incident = assignment.incident
        facility = self.facilities[assignment.facility_id]
        facility.reserved -= incident.demand
        facility.occupied += incident.demand
        self.teams[assignment.team_id].node_id = facility.config.node_id
        del self.active[assignment.team_id]
        self.outcomes[incident.id] = IncidentOutcome(
            incident.id,
            incident.arrival_minute,
            incident.urgency,
            incident.demand,
            status="served",
            team_id=assignment.team_id,
            facility_id=assignment.facility_id,
            assigned_minute=assignment.assigned_minute,
            reached_minute=assignment.reached_minute,
            complete_minute=assignment.complete_minute,
            response_delay_minutes=assignment.reached_minute - incident.arrival_minute,
            approach_edges=assignment.approach.edge_ids,
            onward_edges=assignment.onward.edge_ids,
        )
        self._record("assignment_completed", **self._assignment_details(assignment))

    def _advance_trips(self) -> bool:
        completed = False
        for _, assignment in sorted(self.active.items()):
            if assignment.reached_minute == self.minute:
                self._reach(assignment)
            if assignment.complete_minute == self.minute:
                self._complete(assignment)
                completed = True
        return completed

    def _interrupt(self, assignment: Assignment, node: str, reason: str) -> None:
        incident = assignment.incident
        self.facilities[assignment.facility_id].reserved -= incident.demand
        self.teams[assignment.team_id].node_id = node
        del self.active[assignment.team_id]
        self.pending[incident.id] = incident
        self._record(
            "assignment_interrupted",
            **self._assignment_details(assignment),
            node_id=node,
            reason=reason,
        )

    def _apply_changes(self) -> bool:
        events = self.changes[self.minute]
        if not events:
            return False
        closed = set(self.roads.closed)
        for event in events:
            if isinstance(event, RoadStatusEvent):
                if event.closed:
                    closed.add(event.edge_id)
                else:
                    closed.discard(event.edge_id)
            elif isinstance(event, TeamAvailabilityEvent):
                self.teams[event.team_id].available = event.available
            else:
                self.facilities[event.facility_id].capacity = event.capacity
            self._record("scenario_event", event=event.model_dump())
        self.roads.set_closed(closed)

        for _, assignment in sorted(self.active.items()):
            node, remaining = assignment.progress(self.minute)
            if not self.teams[assignment.team_id].available:
                self._interrupt(assignment, node, "team_unavailable")
            elif closed.intersection(remaining):
                self._interrupt(assignment, node, "road_closed")

        newest_first = sorted(
            self.active.values(),
            key=lambda assignment: (assignment.assigned_minute, assignment.team_id),
            reverse=True,
        )
        for assignment in newest_first:
            facility = self.facilities[assignment.facility_id]
            if facility.reserved > max(0, facility.capacity - facility.occupied):
                node, _ = assignment.progress(self.minute)
                self._interrupt(assignment, node, "capacity_reduced")
        return True

    def _select(self, incident: Incident) -> Assignment | UnservedReason:
        capable = [
            team
            for team in self.teams.values()
            if incident.required_capability in team.config.capabilities
        ]
        if not capable:
            return "no_capable_team"
        free = [
            team
            for team in capable
            if team.available and team.config.id not in self.active
        ]
        if not free:
            return "teams_unavailable"
        suitable = [
            facility
            for facility in self.facilities.values()
            if incident.care_level in facility.config.care_levels
        ]
        if not suitable:
            return "no_suitable_facility"
        available = [
            facility for facility in suitable if facility.remaining >= incident.demand
        ]
        if not available:
            return "facility_capacity"

        approaches = [
            (route.minutes, team.config.id, route)
            for team in free
            if (route := self.roads.shortest(team.node_id, incident.node_id))
            is not None
        ]
        if not approaches:
            return "incident_unreachable"
        destinations = [
            (route.minutes, facility.config.id, route)
            for facility in available
            if (route := self.roads.shortest(incident.node_id, facility.config.node_id))
            is not None
        ]
        if not destinations:
            return "facility_unreachable"

        approach_minutes, team_id, approach = min(approaches)
        onward_minutes, facility_id, onward = min(destinations)
        if (
            self.minute + approach_minutes + onward_minutes
            > self.scenario.horizon_minutes
        ):
            return "horizon"
        return Assignment(
            incident,
            team_id,
            facility_id,
            self.teams[team_id].node_id,
            self.minute,
            approach,
            onward,
        )

    def _plan(self) -> None:
        queue = sorted(
            self.pending.values(),
            key=lambda incident: (
                URGENCY[incident.urgency],
                incident.arrival_minute,
                incident.id,
            ),
        )
        for incident in queue:
            candidate = self._select(incident)
            if not isinstance(candidate, Assignment):
                self.reasons[incident.id] = candidate
                continue
            del self.pending[incident.id]
            self.facilities[candidate.facility_id].reserved += incident.demand
            self.active[candidate.team_id] = candidate
            self._record(
                "assignment_started",
                **self._assignment_details(candidate),
                approach_edges=candidate.approach.edge_ids,
                onward_edges=candidate.onward.edge_ids,
                reached_minute=candidate.reached_minute,
                complete_minute=candidate.complete_minute,
            )
            if candidate.reached_minute == self.minute:
                self._reach(candidate)
            if candidate.complete_minute == self.minute:
                self._complete(candidate)

    def run(self) -> RunResult:
        for minute in range(self.scenario.horizon_minutes + 1):
            self.minute = minute
            completed = self._advance_trips()
            changed = self._apply_changes()
            arrivals = self.arrivals[self.minute]
            for incident in arrivals:
                self.pending[incident.id] = incident
                self._record("incident_arrived", incident_id=incident.id)
            if (
                completed
                or changed
                or arrivals
                or self.minute == self.scenario.horizon_minutes
            ):
                self._plan()

        for incident in sorted(self.pending.values(), key=lambda incident: incident.id):
            reason = self.reasons[incident.id]
            self.outcomes[incident.id] = IncidentOutcome(
                incident.id,
                incident.arrival_minute,
                incident.urgency,
                incident.demand,
                status="unserved",
                reason=reason,
            )
            self._record("incident_unserved", incident_id=incident.id, reason=reason)

        outcomes = tuple(
            self.outcomes[identifier] for identifier in sorted(self.outcomes)
        )
        delays = sorted(
            outcome.response_delay_minutes
            for outcome in outcomes
            if outcome.response_delay_minutes is not None
        )
        summary = RunSummary(
            total_incidents=len(outcomes),
            served_incidents=len(delays),
            unserved_incidents=len(outcomes) - len(delays),
            eligible_demand=sum(outcome.demand for outcome in outcomes),
            served_demand=sum(
                outcome.demand for outcome in outcomes if outcome.status == "served"
            ),
            median_response_minutes=median(delays) if delays else None,
            p90_response_minutes=delays[ceil(0.9 * len(delays)) - 1]
            if delays
            else None,
        )
        return RunResult(summary, outcomes, tuple(self.timeline))


def run_simulation(scenario: Scenario) -> RunResult:
    return Simulation(scenario).run()
