from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from .routing import RoadNetwork, Route
from .schema import Edge, Facility, Incident, Team

UnservedReason = Literal[
    "no_capable_team",
    "teams_unavailable",
    "no_suitable_facility",
    "facility_capacity",
    "incident_unreachable",
    "facility_unreachable",
    "horizon",
    "not_selected",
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
class PlanningSnapshot:
    """Read view of one planning tick, before any candidate is applied."""

    minute: int
    horizon: int
    seed: int
    pending: Mapping[str, Incident]
    teams: Mapping[str, TeamState]
    facilities: Mapping[str, FacilityState]
    busy: frozenset[str]
    edges: Mapping[str, Edge]
    closed: frozenset[str]

    @property
    def time_left(self) -> int:
        return self.horizon - self.minute


@dataclass(frozen=True)
class TripCandidate:
    incident_id: str
    team_id: str
    facility_id: str
    approach: Route
    onward: Route


@dataclass(frozen=True)
class RouteOption:
    identifier: str
    route: Route


@dataclass(frozen=True)
class IncidentOptions:
    incident: Incident
    approaches: tuple[RouteOption, ...]
    destinations: tuple[RouteOption, ...]


def eligible_routes(
    snapshot: PlanningSnapshot, roads: RoadNetwork, incident: Incident
) -> IncidentOptions | UnservedReason:
    capable = [
        team
        for team in snapshot.teams.values()
        if incident.required_capability in team.config.capabilities
    ]
    if not capable:
        return "no_capable_team"
    free = [
        team
        for team in capable
        if team.available and team.config.id not in snapshot.busy
    ]
    if not free:
        return "teams_unavailable"
    suitable = [
        facility
        for facility in snapshot.facilities.values()
        if incident.care_level in facility.config.care_levels
    ]
    if not suitable:
        return "no_suitable_facility"
    available = [
        facility for facility in suitable if facility.remaining >= incident.demand
    ]
    if not available:
        return "facility_capacity"

    approaches = sorted(
        (
            RouteOption(team.config.id, route)
            for team in free
            if (route := roads.shortest(team.node_id, incident.node_id)) is not None
        ),
        key=lambda option: (option.route.minutes, option.identifier),
    )
    if not approaches:
        return "incident_unreachable"
    destinations = sorted(
        (
            RouteOption(facility.config.id, route)
            for facility in available
            if (route := roads.shortest(incident.node_id, facility.config.node_id))
            is not None
        ),
        key=lambda option: (option.route.minutes, option.identifier),
    )
    if not destinations:
        return "facility_unreachable"
    minimum_approach = approaches[0].route.minutes
    minimum_onward = destinations[0].route.minutes
    if minimum_approach + minimum_onward > snapshot.time_left:
        return "horizon"
    return IncidentOptions(
        incident,
        tuple(
            option
            for option in approaches
            if option.route.minutes + minimum_onward <= snapshot.time_left
        ),
        tuple(
            option
            for option in destinations
            if option.route.minutes + minimum_approach <= snapshot.time_left
        ),
    )
