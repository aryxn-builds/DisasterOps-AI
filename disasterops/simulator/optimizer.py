from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass

from ortools import __version__ as ortools_version
from ortools.sat.python import cp_model

from .planning import IncidentOptions, PlanningSnapshot, TripCandidate
from .schema import Urgency

OPTIMIZER_VERSION = 2
TIME_LIMIT_SECONDS = 1.0
DETERMINISTIC_TIME_LIMIT = 0.25
MAX_ROUTE_OPTIONS = 12_000
URGENCY_WEIGHTS = {"critical": 3, "urgent": 2, "routine": 1}


@dataclass(frozen=True)
class SolveResult:
    status: str
    candidates: tuple[TripCandidate, ...] = ()


def solve_batch(
    snapshot: PlanningSnapshot,
    options: tuple[IncidentOptions, ...],
    *,
    time_limit_seconds: float = TIME_LIMIT_SECONDS,
    priority_overrides: Mapping[str, Urgency] | None = None,
) -> SolveResult:
    if not options:
        return SolveResult("no_feasible_assignments")
    if (
        sum(len(item.approaches) + len(item.destinations) for item in options)
        > MAX_ROUTE_OPTIONS
    ):
        return SolveResult("size_limit")

    model = cp_model.CpModel()
    team_load = defaultdict(list)
    facility_load = defaultdict(list)
    priorities = []
    delays = []
    ties = []
    decisions = []
    priorities_by_id = priority_overrides or {}
    # Each term has a fixed integer bound, allowing one lexicographic objective.
    tie_bound = 1
    for index, item in enumerate(options):
        incident = item.incident
        selected = model.new_bool_var(f"serve_{incident.id}")
        approaches = [
            (route, model.new_bool_var(f"team_{incident.id}_{route.identifier}"))
            for route in item.approaches
        ]
        onward = [
            (route, model.new_bool_var(f"facility_{incident.id}_{route.identifier}"))
            for route in item.destinations
        ]
        model.add(sum(var for _, var in approaches) == selected)
        model.add(sum(var for _, var in onward) == selected)
        approach_minutes = sum(option.route.minutes * var for option, var in approaches)
        onward_minutes = sum(option.route.minutes * var for option, var in onward)
        model.add(approach_minutes + onward_minutes <= snapshot.time_left * selected)

        for option, var in approaches:
            team_load[option.identifier].append(var)
        for option, var in onward:
            facility_load[option.identifier].append(incident.demand * var)
        priority = priorities_by_id.get(incident.id, incident.urgency)
        priorities.append(URGENCY_WEIGHTS[priority] * incident.demand * selected)
        delays.append(
            (snapshot.minute - incident.arrival_minute) * selected + approach_minutes
        )
        ties.append(index * selected)
        ties.extend(rank * var for rank, (_, var) in enumerate(approaches))
        ties.extend(rank * var for rank, (_, var) in enumerate(onward))
        tie_bound += index + len(approaches) + len(onward)
        decisions.append((incident.id, selected, approaches, onward))

    for variables in team_load.values():
        model.add_at_most_one(variables)
    for identifier, terms in facility_load.items():
        model.add(sum(terms) <= snapshot.facilities[identifier].remaining)

    delay_bound = snapshot.horizon * len(options) + 1
    model.maximize(
        sum(priorities) * delay_bound * tie_bound - sum(delays) * tie_bound - sum(ties)
    )
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = snapshot.seed
    solver.parameters.max_time_in_seconds = time_limit_seconds
    solver.parameters.max_deterministic_time = DETERMINISTIC_TIME_LIMIT
    status = solver.solve(model)
    status_name = (
        "timeout" if status == cp_model.UNKNOWN else solver.status_name(status).lower()
    )
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return SolveResult(status_name)

    candidates = []
    for incident_id, selected, approaches, destinations in decisions:
        if solver.boolean_value(selected):
            approach = next(
                option for option, var in approaches if solver.boolean_value(var)
            )
            destination = next(
                option for option, var in destinations if solver.boolean_value(var)
            )
            candidates.append(
                TripCandidate(
                    incident_id,
                    approach.identifier,
                    destination.identifier,
                    approach.route,
                    destination.route,
                )
            )
    return SolveResult(status_name, tuple(candidates))


def solver_manifest() -> dict:
    return {
        "name": "OR-Tools CP-SAT",
        "version": ortools_version,
        "workers": 1,
        "time_limit_seconds": TIME_LIMIT_SECONDS,
        "deterministic_time_limit": DETERMINISTIC_TIME_LIMIT,
        "max_route_options": MAX_ROUTE_OPTIONS,
        "urgency_weights": URGENCY_WEIGHTS,
    }
