import csv
import json

import pytest

from disasterops.simulator.__main__ import main
from disasterops.simulator.engine import run_simulation
from disasterops.simulator.routing import RoadNetwork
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
