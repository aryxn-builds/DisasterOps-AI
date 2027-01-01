from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from dataclasses import asdict, dataclass
from math import ceil
from statistics import median
from time import monotonic, perf_counter
from typing import TYPE_CHECKING, Literal

from .candidate_validation import validate_candidates
from .dead_end import repair_dead_end
from .planning import (
    FacilityState,
    IncidentOptions,
    PlanningSnapshot,
    TeamState,
    TripCandidate,
    UnservedReason,
    eligible_routes,
)
from .routing import RoadNetwork, Route
from .schema import (
    Incident,
    RoadStatusEvent,
    Scenario,
    TeamAvailabilityEvent,
)

STRATEGY = "nearest-reachable"
OPTIMIZED_STRATEGY = "ortools"
AGENT_STRATEGY = "agent-assisted"
BASELINE_VERSION = 2
URGENCY = {"critical": 0, "urgent": 1, "routine": 2}
Strategy = Literal["nearest-reachable", "ortools", "agent-assisted"]
TimingRecorder = Callable[[str, str, float], None]

if TYPE_CHECKING:
    from .agents import AgentAdvisor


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
    first_response_minute: int | None = None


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


class RunTimeLimit(TimeoutError):
    pass


class Simulation:
    def __init__(
        self,
        scenario: Scenario,
        strategy: Strategy,
        agent: AgentAdvisor | None = None,
        *,
        deadline: float | None = None,
        record_timing: TimingRecorder | None = None,
    ):
        if (strategy == AGENT_STRATEGY) != (agent is not None):
            raise ValueError(
                "Agent assistance requires an advisor and the agent-assisted strategy"
            )
        self.scenario = scenario
        self.strategy = strategy
        self.agent = agent.for_simulation(scenario) if agent is not None else None
        self.deadline = deadline
        self.record_timing = record_timing
        self.roads = RoadNetwork(scenario.nodes, scenario.edges)
        self.edges = {edge.id: edge for edge in scenario.edges}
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
        self.first_responses: dict[str, int] = {}
        self.timeline: list[TimelineEvent] = []
        self.minute = 0

    def _record(self, event_type: str, **details) -> None:
        self.timeline.append(TimelineEvent(self.minute, event_type, details))

    def _check_deadline(self) -> None:
        if self.deadline is not None and monotonic() >= self.deadline:
            raise RunTimeLimit("The local browser run exceeded its time limit")

    @staticmethod
    def _assignment_details(assignment: Assignment) -> dict:
        return {
            "incident_id": assignment.incident.id,
            "team_id": assignment.team_id,
            "facility_id": assignment.facility_id,
        }

    def _reach(self, assignment: Assignment) -> None:
        self.first_responses.setdefault(assignment.incident.id, self.minute)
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
            response_delay_minutes=self.first_responses[incident.id]
            - incident.arrival_minute,
            approach_edges=assignment.approach.edge_ids,
            onward_edges=assignment.onward.edge_ids,
            first_response_minute=self.first_responses[incident.id],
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

    def _snapshot(self) -> PlanningSnapshot:
        return PlanningSnapshot(
            self.minute,
            self.scenario.horizon_minutes,
            self.scenario.seed,
            self.pending,
            self.teams,
            self.facilities,
            frozenset(self.active),
            self.edges,
            self.roads.closed,
        )

    def _queue(self) -> list[Incident]:
        return sorted(
            self.pending.values(),
            key=lambda incident: (
                URGENCY[incident.urgency],
                incident.arrival_minute,
                incident.id,
            ),
        )

    def _start(self, candidate: TripCandidate) -> bool:
        incident = self.pending.pop(candidate.incident_id)
        assignment = Assignment(
            incident,
            candidate.team_id,
            candidate.facility_id,
            self.teams[candidate.team_id].node_id,
            self.minute,
            candidate.approach,
            candidate.onward,
        )
        self.facilities[assignment.facility_id].reserved += incident.demand
        self.active[assignment.team_id] = assignment
        self._record(
            "assignment_started",
            **self._assignment_details(assignment),
            approach_edges=assignment.approach.edge_ids,
            onward_edges=assignment.onward.edge_ids,
            reached_minute=assignment.reached_minute,
            complete_minute=assignment.complete_minute,
        )
        if assignment.reached_minute == self.minute:
            self._reach(assignment)
        if assignment.complete_minute == self.minute:
            self._complete(assignment)
            return True
        return False

    def _plan_nearest(self) -> None:
        for incident in self._queue():
            options = eligible_routes(self._snapshot(), self.roads, incident)
            if not isinstance(options, IncidentOptions):
                self.reasons[incident.id] = options
                continue
            approach, onward = options.approaches[0], options.destinations[0]
            self._start(
                TripCandidate(
                    incident.id,
                    approach.identifier,
                    onward.identifier,
                    approach.route,
                    onward.route,
                )
            )

    def _plan_optimized(self) -> None:
        from .optimizer import solve_batch

        # Only repeat this tick when a zero-minute trip freed a team.
        while self.pending:
            self._check_deadline()
            snapshot = self._snapshot()
            eligible = []
            for incident in self._queue():
                options = eligible_routes(snapshot, self.roads, incident)
                if isinstance(options, IncidentOptions):
                    eligible.append(options)
                    self.reasons[incident.id] = "not_selected"
                else:
                    self.reasons[incident.id] = options

            options = tuple(eligible)
            priorities = {}
            if self.agent is not None and options:
                priorities, audit = self.agent.advise(snapshot, options)
                self._record("agent_decision", **audit)
            started = perf_counter() if self.record_timing else None
            if priorities:
                result = solve_batch(snapshot, options, priority_overrides=priorities)
            else:
                result = solve_batch(snapshot, options)
            if self.record_timing and started is not None:
                self.record_timing("solver", result.status, perf_counter() - started)
            candidates = result.candidates
            issues = validate_candidates(snapshot, candidates)
            fallback = None
            repair = None
            if issues:
                fallback = "invalid_candidate"
            elif (eligible or result.candidates) and result.status not in {
                "optimal",
                "feasible",
            }:
                fallback = result.status
            elif eligible and not result.candidates:
                fallback = "empty_solution"
            elif candidates:
                candidates, repair = repair_dead_end(
                    snapshot, self.roads, options, candidates
                )
                if repair is not None:
                    issues = validate_candidates(snapshot, candidates)
                    if issues:
                        fallback = "invalid_candidate"
            self._record(
                "optimizer_decision",
                status=result.status,
                eligible_incidents=len(eligible),
                accepted_assignments=0 if fallback else len(candidates),
                fallback_reason=fallback,
                validation_issues=[asdict(item) for item in issues],
                dead_end_repair=asdict(repair)
                if repair is not None and not fallback
                else None,
            )
            if fallback:
                self._plan_nearest()
                return
            released = False
            for candidate in candidates:
                if self._start(candidate):
                    released = True
            if not released:
                return

    def _plan(self) -> None:
        if self.strategy in (OPTIMIZED_STRATEGY, AGENT_STRATEGY):
            self._plan_optimized()
        else:
            self._plan_nearest()

    def run(self) -> RunResult:
        for minute in range(self.scenario.horizon_minutes + 1):
            self._check_deadline()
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
            first_response = self.first_responses.get(incident.id)
            self.outcomes[incident.id] = IncidentOutcome(
                incident.id,
                incident.arrival_minute,
                incident.urgency,
                incident.demand,
                status="unserved",
                reason=reason,
                first_response_minute=first_response,
                response_delay_minutes=(
                    None
                    if first_response is None
                    else first_response - incident.arrival_minute
                ),
            )
            self._record("incident_unserved", incident_id=incident.id, reason=reason)

        outcomes = tuple(
            self.outcomes[identifier] for identifier in sorted(self.outcomes)
        )
        served = tuple(outcome for outcome in outcomes if outcome.status == "served")
        delays = sorted(
            outcome.response_delay_minutes
            for outcome in served
            if outcome.response_delay_minutes is not None
        )
        summary = RunSummary(
            total_incidents=len(outcomes),
            served_incidents=len(served),
            unserved_incidents=len(outcomes) - len(served),
            eligible_demand=sum(outcome.demand for outcome in outcomes),
            served_demand=sum(outcome.demand for outcome in served),
            median_response_minutes=median(delays) if delays else None,
            p90_response_minutes=delays[ceil(0.9 * len(delays)) - 1]
            if delays
            else None,
        )
        return RunResult(summary, outcomes, tuple(self.timeline))


def run_simulation(
    scenario: Scenario,
    strategy: Strategy = STRATEGY,
    *,
    agent: AgentAdvisor | None = None,
    deadline: float | None = None,
    record_timing: TimingRecorder | None = None,
) -> RunResult:
    return Simulation(
        scenario, strategy, agent, deadline=deadline, record_timing=record_timing
    ).run()
