from dataclasses import dataclass

from .planning import IncidentOptions, PlanningSnapshot, TripCandidate
from .routing import RoadNetwork, Route


@dataclass(frozen=True)
class DeadEndRepair:
    team_id: str
    protected_incident_id: str
    original_incident_id: str
    original_facility_id: str
    replacement_incident_id: str
    replacement_facility_id: str


def _first_trip(
    snapshot: PlanningSnapshot,
    roads: RoadNetwork,
    team_id: str,
    first: IncidentOptions,
    approach: Route,
    following: IncidentOptions,
    remaining: dict[str, int],
) -> TripCandidate | None:
    for destination in first.destinations:
        facility_id = destination.identifier
        if remaining[facility_id] < first.incident.demand:
            continue
        next_approach = roads.shortest(
            snapshot.facilities[facility_id].config.node_id, following.incident.node_id
        )
        if next_approach is None:
            continue
        travel = approach.minutes + destination.route.minutes + next_approach.minutes
        for next_destination in following.destinations:
            next_capacity = remaining[next_destination.identifier]
            if next_destination.identifier == facility_id:
                next_capacity -= first.incident.demand
            if (
                next_capacity >= following.incident.demand
                and travel + next_destination.route.minutes <= snapshot.time_left
            ):
                return TripCandidate(
                    first.incident.id, team_id, facility_id, approach, destination.route
                )
    return None


def repair_dead_end(
    snapshot: PlanningSnapshot,
    roads: RoadNetwork,
    options: tuple[IncidentOptions, ...],
    candidates: tuple[TripCandidate, ...],
) -> tuple[tuple[TripCandidate, ...], DeadEndRepair | None]:
    """Make one repair when a trip would strand another incident's only team."""
    by_incident = {item.incident.id: item for item in options}
    chosen = {candidate.incident_id for candidate in candidates}
    waiting = [
        item
        for item in options
        if item.incident.id not in chosen and len(item.approaches) == 1
    ]
    if not waiting:
        return candidates, None
    remaining = {key: state.remaining for key, state in snapshot.facilities.items()}
    for candidate in candidates:
        remaining[candidate.facility_id] -= snapshot.pending[
            candidate.incident_id
        ].demand

    for index, original in enumerate(candidates):
        current = by_incident[original.incident_id]
        destination_node = snapshot.facilities[original.facility_id].config.node_id
        for protected in waiting:
            only_approach = protected.approaches[0]
            if (
                only_approach.identifier != original.team_id
                or roads.shortest(destination_node, protected.incident.node_id)
                is not None
            ):
                continue
            available = remaining.copy()
            available[original.facility_id] += current.incident.demand
            replacement = _first_trip(
                snapshot,
                roads,
                original.team_id,
                current,
                original.approach,
                protected,
                available,
            ) or _first_trip(
                snapshot,
                roads,
                original.team_id,
                protected,
                only_approach.route,
                current,
                available,
            )
            if replacement is not None:
                return (
                    (*candidates[:index], replacement, *candidates[index + 1 :]),
                    DeadEndRepair(
                        original.team_id,
                        protected.incident.id,
                        original.incident_id,
                        original.facility_id,
                        replacement.incident_id,
                        replacement.facility_id,
                    ),
                )
    return candidates, None
