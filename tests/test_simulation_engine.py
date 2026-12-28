import csv
import json

import pytest

from disasterops.simulator.__main__ import main
from disasterops.simulator.candidate_validation import validate_candidates
from disasterops.simulator.engine import (
    OPTIMIZED_STRATEGY,
    STRATEGY,
    Simulation,
    run_simulation,
)
from disasterops.simulator.optimizer import solve_batch
from disasterops.simulator.planning import (
    IncidentOptions,
    TripCandidate,
    eligible_routes,
)
from disasterops.simulator.routing import RoadNetwork, Route
from disasterops.simulator.schema import Scenario


def make_incident(identifier="inc", **overrides):
    return {
        "id": identifier,
        "node_id": "incident",
        "arrival_minute": 0,
        "demand": 2,
        "urgency": "urgent",
        "required_capability": "water_rescue",
        "care_level": "general",
    } | overrides


def make_team(identifier="team", **overrides):
    return {
        "id": identifier,
        "node_id": "base",
        "capabilities": ["water_rescue"],
        "available": True,
    } | overrides


def road(identifier, from_node, to_node, minutes):
    return {
        "id": identifier,
        "from_node": from_node,
        "to_node": to_node,
        "travel_minutes": minutes,
    }


def scenario(**overrides):
    return Scenario.model_validate(
        {
            "schema_version": 1,
            "id": "test-fixture",
            "title": "Synthetic test fixture",
            "seed": 7,
            "horizon_minutes": 20,
            "nodes": [
                {"id": identifier, "x": index, "y": 0}
                for index, identifier in enumerate(
                    ("base", "incident", "hospital", "detour")
                )
            ],
            "edges": [
                road("approach", "base", "incident", 2),
                road("transfer", "incident", "hospital", 3),
            ],
            "incidents": [make_incident()],
            "teams": [make_team()],
            "facilities": [
                {
                    "id": "facility",
                    "node_id": "hospital",
                    "care_levels": ["general"],
                    "capacity": 4,
                },
            ],
            "events": [],
        }
        | overrides
    )


def test_routing_is_directed_and_switches_closed_and_parallel_edges():
    sample = scenario(
        edges=[
            road("z-fast", "base", "incident", 2),
            road("a-fast", "base", "incident", 2),
            road("slow", "base", "incident", 7),
            road("detour-first", "base", "detour", 2),
            road("detour-last", "detour", "incident", 3),
        ]
    )
    network = RoadNetwork(sample.nodes, sample.edges)
    assert network.shortest("base", "incident").edge_ids == ("a-fast",)
    assert network.shortest("incident", "base") is None
    network.set_closed({"a-fast"})
    assert network.shortest("base", "incident").edge_ids == ("z-fast",)
    network.set_closed({"a-fast", "z-fast"})
    detour = network.shortest("base", "incident")
    assert detour.edge_ids == ("detour-first", "detour-last")
    assert detour.minutes == 5
    network.set_closed(set())
    assert network.shortest("base", "incident").edge_ids == ("a-fast",)


def test_clock_orders_simultaneous_incidents_and_allows_completion_at_horizon():
    sample = scenario(
        horizon_minutes=5,
        incidents=[
            make_incident("a-routine", urgency="routine"),
            make_incident("z-critical", urgency="critical"),
        ],
        edges=[
            road("approach", "base", "incident", 2),
            road("transfer", "incident", "hospital", 3),
            road("return", "hospital", "incident", 1),
        ],
    )
    run = run_simulation(sample)
    waiting, served = run.incidents
    assert (
        served.incident_id,
        served.assigned_minute,
        served.reached_minute,
        served.complete_minute,
    ) == ("z-critical", 0, 2, 5)
    assert served.response_delay_minutes == 2
    assert (waiting.status, waiting.reason) == ("unserved", "horizon")
    assert run.summary.served_demand == 2
    assert run.summary.eligible_demand == 4
    assert [event.minute for event in run.timeline] == sorted(
        event.minute for event in run.timeline
    )


def test_capacity_drop_interrupts_newest_reservation_without_overbooking():
    sample = scenario(
        teams=[make_team("team-b"), make_team("team-a")],
        incidents=[make_incident("first"), make_incident("second")],
        events=[
            {
                "id": "capacity-drop",
                "type": "facility_capacity",
                "minute": 1,
                "facility_id": "facility",
                "capacity": 2,
            }
        ],
    )
    run = run_simulation(sample)
    first, second = run.incidents
    assert (first.status, first.team_id) == ("served", "team-a")
    assert (second.status, second.reason) == ("unserved", "facility_capacity")
    interrupted = [
        event for event in run.timeline if event.type == "assignment_interrupted"
    ]
    assert len(interrupted) == 1
    assert interrupted[0].minute == 1
    assert interrupted[0].details["team_id"] == "team-b"
    assert interrupted[0].details["reason"] == "capacity_reduced"


def test_closure_interrupts_active_trip_releases_capacity_and_replans():
    sample = scenario(
        edges=[
            road("approach", "base", "incident", 2),
            road("transfer", "incident", "hospital", 3),
            road("onward-detour", "incident", "detour", 2),
            road("detour-hospital", "detour", "hospital", 3),
        ],
        facilities=[
            {
                "id": "facility",
                "node_id": "hospital",
                "care_levels": ["general"],
                "capacity": 2,
            }
        ],
        events=[
            {
                "id": "closure",
                "type": "road_status",
                "minute": 1,
                "edge_id": "transfer",
                "closed": True,
            }
        ],
    )
    run = run_simulation(sample)
    outcome = run.incidents[0]
    assert (outcome.status, outcome.assigned_minute, outcome.complete_minute) == (
        "served",
        1,
        8,
    )
    assert outcome.onward_edges == ("onward-detour", "detour-hospital")
    interrupted = next(
        event for event in run.timeline if event.type == "assignment_interrupted"
    )
    assert interrupted.details["reason"] == "road_closed"
    assert interrupted.details["node_id"] == "base"


@pytest.mark.parametrize("strategy", [STRATEGY, OPTIMIZED_STRATEGY])
@pytest.mark.parametrize("has_detour", [True, False])
def test_first_response_survives_post_contact_interruption(strategy, has_detour):
    edges = [
        road("approach", "base", "incident", 2),
        road("transfer", "incident", "hospital", 4),
    ]
    if has_detour:
        edges += [
            road("detour-start", "incident", "detour", 2),
            road("detour-end", "detour", "hospital", 4),
        ]
    sample = scenario(
        edges=edges,
        events=[
            {
                "id": "closure",
                "type": "road_status",
                "minute": 3,
                "edge_id": "transfer",
                "closed": True,
            }
        ],
    )
    run = run_simulation(sample, strategy)
    outcome = run.incidents[0]
    assert (outcome.first_response_minute, outcome.response_delay_minutes) == (2, 2)
    contacts = [
        event.minute for event in run.timeline if event.type == "incident_reached"
    ]
    if has_detour:
        assert contacts == [2, 3]
        assert (outcome.status, outcome.reached_minute, outcome.complete_minute) == (
            "served",
            3,
            9,
        )
        assert run.summary.served_incidents == 1
        assert (
            run.summary.median_response_minutes == run.summary.p90_response_minutes == 2
        )
    else:
        assert contacts == [2]
        assert (outcome.status, outcome.reason, outcome.reached_minute) == (
            "unserved",
            "facility_unreachable",
            None,
        )
        assert (
            run.summary.served_incidents,
            run.summary.unserved_incidents,
            run.summary.served_demand,
        ) == (0, 1, 0)
        assert (
            run.summary.median_response_minutes
            is run.summary.p90_response_minutes
            is None
        )


def test_unavailable_team_resumes_from_last_reached_node():
    sample = scenario(
        edges=[
            road("first", "base", "detour", 1),
            road("second", "detour", "incident", 2),
            road("transfer", "incident", "hospital", 3),
        ],
        events=[
            {
                "id": "offline",
                "type": "team_availability",
                "minute": 1,
                "team_id": "team",
                "available": False,
            },
            {
                "id": "online",
                "type": "team_availability",
                "minute": 4,
                "team_id": "team",
                "available": True,
            },
        ],
    )
    run = run_simulation(sample)
    assert run.incidents[0].approach_edges == ("second",)
    assert run.incidents[0].reached_minute == 6
    interrupted = next(
        event for event in run.timeline if event.type == "assignment_interrupted"
    )
    assert interrupted.details["node_id"] == "detour"
    assert interrupted.details["reason"] == "team_unavailable"


@pytest.mark.parametrize(
    ("overrides", "reason"),
    [
        ({"edges": []}, "incident_unreachable"),
        ({"edges": [road("approach", "base", "incident", 2)]}, "facility_unreachable"),
        ({"teams": [make_team(available=False)]}, "teams_unavailable"),
        ({"teams": [make_team(capabilities=["medical_transport"])]}, "no_capable_team"),
        ({"facilities": []}, "no_suitable_facility"),
    ],
)
def test_unserved_incidents_have_specific_reasons(overrides, reason):
    run = run_simulation(scenario(**overrides))
    assert run.incidents[0].reason == reason
    assert run.summary.served_incidents == 0
    assert run.summary.median_response_minutes is None


def test_zero_minute_trip_finishes_without_releasing_occupied_capacity():
    sample = scenario(
        teams=[make_team(node_id="hospital")],
        facilities=[
            {
                "id": "facility",
                "node_id": "hospital",
                "care_levels": ["general"],
                "capacity": 2,
            }
        ],
        incidents=[
            make_incident("first", node_id="hospital"),
            make_incident("second", node_id="hospital"),
        ],
    )
    result = run_simulation(sample)
    assert result.incidents[0].complete_minute == 0
    assert result.incidents[0].response_delay_minutes == 0
    assert result.incidents[1].reason == "facility_capacity"


def test_flood_v1_cli_exports_are_reproducible_and_do_not_overwrite(tmp_path, capsys):
    first, second = tmp_path / "first-run", tmp_path / "second-run"
    filenames = {"scenario.json", "manifest.json", "results.json", "results.csv"}
    for folder in (first, second):
        assert main(["run", "--output-dir", str(folder)]) == 0
        assert {path.name for path in folder.iterdir()} == filenames
    assert all(
        (first / name).read_bytes() == (second / name).read_bytes()
        for name in filenames
    )
    manifest = json.loads((first / "manifest.json").read_text(encoding="utf-8"))
    assert (manifest["scenario_id"], manifest["seed"], manifest["strategy"]) == (
        "flood-v1",
        42,
        "nearest-reachable",
    )
    result = json.loads((first / "results.json").read_text(encoding="utf-8"))
    summary = result["summary"]
    assert (
        summary["total_incidents"]
        == summary["served_incidents"] + summary["unserved_incidents"]
        == 20
    )
    assert 0 < summary["served_demand"] <= summary["eligible_demand"]
    with (first / "results.csv").open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    assert [row["incident_id"] for row in rows] == [
        record["incident_id"] for record in result["incidents"]
    ]
    assert [row["first_response_minute"] for row in rows] == [
        ""
        if record["first_response_minute"] is None
        else str(record["first_response_minute"])
        for record in result["incidents"]
    ]
    assert any(event["type"] == "scenario_event" for event in result["timeline"])
    original = (first / "results.json").read_bytes()
    assert main(["run", "--output-dir", str(first)]) == 1
    assert "already exists" in capsys.readouterr().err
    assert (first / "results.json").read_bytes() == original

    bad_scenario = tmp_path / "bad.json"
    bad_scenario.write_text("{}", encoding="utf-8")
    target = tmp_path / "invalid-output"
    assert main(["run", str(bad_scenario), "--output-dir", str(target)]) == 1
    assert not target.exists()


def test_optimizer_assigns_specialized_teams_to_a_known_optimum():
    sample = scenario(
        horizon_minutes=8,
        edges=[
            road("approach", "base", "incident", 2),
            road("alternate", "detour", "incident", 4),
            road("transfer", "incident", "hospital", 3),
        ],
        incidents=[
            make_incident("a-water"),
            make_incident("z-medical", required_capability="medical_transport"),
        ],
        teams=[
            make_team("flex", capabilities=["water_rescue", "medical_transport"]),
            make_team("water-only", node_id="detour"),
        ],
    )
    baseline = run_simulation(sample)
    optimized = run_simulation(sample, OPTIMIZED_STRATEGY)
    assert baseline.summary.served_incidents == 1
    assert optimized.summary.served_incidents == 2
    assert optimized.summary.served_demand == 4
    assert [outcome.team_id for outcome in optimized.incidents] == [
        "water-only",
        "flex",
    ]
    first = next(
        event for event in optimized.timeline if event.type == "optimizer_decision"
    )
    assert first.details["status"] == "optimal"
    assert first.details["accepted_assignments"] == 2
    assert first.details["validation_issues"] == []


@pytest.mark.parametrize(
    ("horizon", "alternate_capacity", "expected_first", "expected_facility", "served"),
    [
        (10, None, "older", "receiving", 2),
        (10, 2, "newer", "receiving", 2),
        (10, 1, "older", "receiving", 2),
        (6, None, "newer", "cul-de-sac", 1),
    ],
)
def test_optimizer_repairs_only_feasible_one_way_dead_ends(
    horizon, alternate_capacity, expected_first, expected_facility, served
):
    edges = [
        road("to-older", "base", "incident", 3),
        road("older-transfer", "incident", "hospital", 1),
        road("to-newer", "base", "detour", 1),
        road("receiving-to-newer", "hospital", "detour", 1),
        road("newer-transfer", "detour", "sink", 1),
    ]
    receiving = {
        "id": "receiving",
        "node_id": "hospital",
        "care_levels": ["critical"],
        "capacity": 1,
    }
    if alternate_capacity is not None:
        receiving["care_levels"].append("general")
        receiving["capacity"] = alternate_capacity
        edges += [
            road("newer-alternate", "detour", "hospital", 2),
            road("receiving-to-older", "hospital", "incident", 1),
        ]
    sample = scenario(
        horizon_minutes=horizon,
        nodes=[
            {"id": node, "x": 0, "y": 0}
            for node in ("base", "incident", "hospital", "detour", "sink")
        ],
        edges=edges,
        incidents=[
            make_incident("older", care_level="critical", demand=1),
            make_incident("newer", node_id="detour", arrival_minute=1, demand=1),
        ],
        facilities=[
            receiving,
            {
                "id": "cul-de-sac",
                "node_id": "sink",
                "care_levels": ["general"],
                "capacity": 1,
            },
        ],
        teams=[make_team(available=False)],
        events=[
            {
                "id": "online",
                "type": "team_availability",
                "minute": 1,
                "team_id": "team",
                "available": True,
            }
        ],
    )
    run = run_simulation(sample, OPTIMIZED_STRATEGY)
    decision = next(
        event
        for event in run.timeline
        if event.type == "optimizer_decision" and event.minute == 1
    )
    first = next(event for event in run.timeline if event.type == "assignment_started")
    assert (first.details["incident_id"], first.details["facility_id"]) == (
        expected_first,
        expected_facility,
    )
    assert decision.details["fallback_reason"] is None
    assert run.summary.served_incidents == served
    repair = decision.details["dead_end_repair"]
    if served == 2:
        assert repair == {
            "team_id": "team",
            "protected_incident_id": "older",
            "original_incident_id": "newer",
            "original_facility_id": "cul-de-sac",
            "replacement_incident_id": expected_first,
            "replacement_facility_id": expected_facility,
        }
        assert run_simulation(sample).summary.served_incidents == 2
    else:
        assert repair is None


def test_optimizer_does_not_reserve_more_than_a_facility_can_hold():
    sample = scenario(
        teams=[make_team("team-a"), make_team("team-b")],
        incidents=[make_incident("first"), make_incident("second")],
        facilities=[
            {
                "id": "facility",
                "node_id": "hospital",
                "care_levels": ["general"],
                "capacity": 3,
            }
        ],
    )
    result = run_simulation(sample, OPTIMIZED_STRATEGY)
    assert result.summary.served_demand == 2
    assert result.summary.served_incidents == 1
    assert "facility_capacity" in [outcome.reason for outcome in result.incidents]


def test_validator_rejects_conflicting_batch_and_tampered_routes():
    sample = scenario(
        horizon_minutes=4,
        incidents=[make_incident("first"), make_incident("second")],
        facilities=[
            {
                "id": "facility",
                "node_id": "hospital",
                "care_levels": ["general"],
                "capacity": 2,
            }
        ],
    )
    simulator = Simulation(sample, OPTIMIZED_STRATEGY)
    simulator.pending.update((incident.id, incident) for incident in sample.incidents)
    simulator.teams["team"].available = False
    simulator.roads.set_closed({"transfer"})
    snapshot = simulator._snapshot()
    approach, onward = sample.edges
    candidates = (
        TripCandidate(
            "first", "team", "facility", Route(1, (approach,)), Route(3, (onward,))
        ),
        TripCandidate(
            "second", "team", "facility", Route(2, (approach,)), Route(3, (onward,))
        ),
        TripCandidate(
            "second", "team", "facility", Route(2, (approach,)), Route(3, (onward,))
        ),
        TripCandidate(
            "missing", "team", "facility", Route(2, (approach,)), Route(3, (onward,))
        ),
    )
    codes = {item.code for item in validate_candidates(snapshot, candidates)}
    assert codes == {
        "team_unavailable",
        "invalid_approach",
        "invalid_onward",
        "horizon",
        "duplicate_team",
        "duplicate_incident",
        "facility_capacity",
        "unknown_reference",
    }
    assert simulator.facilities["facility"].reserved == 0
    assert set(simulator.pending) == {"first", "second"}


def test_validator_checks_busy_team_capability_and_facility_fit():
    sample = scenario(
        incidents=[
            make_incident(
                required_capability="medical_transport", care_level="critical"
            )
        ]
    )
    simulator = Simulation(sample, OPTIMIZED_STRATEGY)
    simulator.pending["inc"] = sample.incidents[0]
    snapshot = simulator._snapshot()
    from dataclasses import replace

    snapshot = replace(snapshot, busy=frozenset({"team"}))
    candidate = TripCandidate(
        "inc",
        "team",
        "facility",
        Route(2, (sample.edges[0],)),
        Route(3, (sample.edges[1],)),
    )
    assert {issue.code for issue in validate_candidates(snapshot, (candidate,))} == {
        "team_unavailable",
        "ineligible_team",
        "ineligible_facility",
    }


def test_solver_budget_expiry_uses_reported_baseline_fallback(monkeypatch):
    sample = scenario()
    simulator = Simulation(sample, OPTIMIZED_STRATEGY)
    simulator.pending["inc"] = sample.incidents[0]
    snapshot = simulator._snapshot()
    options = eligible_routes(snapshot, simulator.roads, sample.incidents[0])
    assert isinstance(options, IncidentOptions)
    assert solve_batch(snapshot, (options,), time_limit_seconds=0).status == "timeout"

    def time_limited(snapshot, options):
        return solve_batch(snapshot, options, time_limit_seconds=0)

    monkeypatch.setattr("disasterops.simulator.optimizer.solve_batch", time_limited)
    result = run_simulation(sample, OPTIMIZED_STRATEGY)
    assert result.incidents == run_simulation(sample).incidents
    decision = next(
        event for event in result.timeline if event.type == "optimizer_decision"
    )
    assert (
        decision.details["status"] == decision.details["fallback_reason"] == "timeout"
    )
    assert decision.details["accepted_assignments"] == 0


def test_engine_rejects_whole_invalid_plan_before_any_reservation(monkeypatch):
    from disasterops.simulator.optimizer import SolveResult

    sample = scenario(incidents=[make_incident("first"), make_incident("second")])

    def conflicting_batch(snapshot, options):
        return SolveResult(
            "optimal",
            tuple(
                TripCandidate(
                    item.incident.id,
                    "team",
                    "facility",
                    item.approaches[0].route,
                    item.destinations[0].route,
                )
                for item in options
            ),
        )

    monkeypatch.setattr(
        "disasterops.simulator.optimizer.solve_batch", conflicting_batch
    )
    result = run_simulation(sample, OPTIMIZED_STRATEGY)
    decision = next(
        event for event in result.timeline if event.type == "optimizer_decision"
    )
    assert decision.details["fallback_reason"] == "invalid_candidate"
    assert decision.details["accepted_assignments"] == 0
    assert decision.details["validation_issues"] == [
        {"code": "duplicate_team", "incident_id": "second"}
    ]
    assert result.incidents == run_simulation(sample).incidents


def test_optimizer_reports_no_feasible_assignments_without_solver_fallback():
    sample = scenario(edges=[])
    result = run_simulation(sample, OPTIMIZED_STRATEGY)
    assert result.incidents[0].reason == "incident_unreachable"
    decisions = [
        event for event in result.timeline if event.type == "optimizer_decision"
    ]
    assert decisions
    assert {event.details["status"] for event in decisions} == {
        "no_feasible_assignments"
    }
    assert all(event.details["fallback_reason"] is None for event in decisions)


def test_flood_comparison_exports_paired_reproducible_runs(tmp_path):
    folders = [tmp_path / "comparison", tmp_path / "replay"]
    for directory in folders:
        assert main(["compare", "--output-dir", str(directory)]) == 0
    first, replay = folders
    keys = ["comparison.json"] + [
        f"{strategy}/{name}"
        for strategy in (STRATEGY, OPTIMIZED_STRATEGY)
        for name in ("scenario.json", "manifest.json", "results.json", "results.csv")
    ]
    assert all(
        (first / key).read_bytes() == (replay / key).read_bytes() for key in keys
    )
    comparison = json.loads((first / "comparison.json").read_text(encoding="utf-8"))
    baseline = comparison["strategies"][STRATEGY]
    optimized = comparison["strategies"][OPTIMIZED_STRATEGY]
    assert baseline["served_incidents"] == 15
    assert baseline["eligible_demand"] == optimized["eligible_demand"] == 37
    assert baseline["p90_response_minutes"] == 63
    assert optimized["p90_response_minutes"] == 28
    assert comparison["rejected_batches"] == comparison["fallback_count"] == 0
    assert comparison["dead_end_repairs"] == 0
    assert comparison["solver_status_counts"]["optimal"] == 15
    baseline_manifest, optimizer_manifest = [
        json.loads((first / kind / "manifest.json").read_text(encoding="utf-8"))
        for kind in (STRATEGY, OPTIMIZED_STRATEGY)
    ]
    assert baseline_manifest["scenario_sha256"] == optimizer_manifest["scenario_sha256"]
    assert optimizer_manifest["solver"]["name"] == "OR-Tools CP-SAT"
    assert main(["compare", "--output-dir", str(first)]) == 1
    final_report = json.loads((first / "comparison.json").read_text(encoding="utf-8"))
    assert final_report == comparison
