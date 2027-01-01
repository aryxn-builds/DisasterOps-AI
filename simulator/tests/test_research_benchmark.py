import csv
import json
from dataclasses import replace

from disasterops.simulator.__main__ import main
from disasterops.simulator.agent_providers import (
    Endpoint,
    ProviderFailure,
    ProviderReply,
)
from disasterops.simulator.agents import FLOOD_OBSERVATIONS, load_observations
from disasterops.simulator.engine import run_simulation
from disasterops.simulator.research import COHORT, SEEDS, VARIANTS, _case, run_benchmark
from disasterops.simulator.research_audit import audit_assignments
from disasterops.simulator.scenarios import BUNDLED_SCENARIOS, load_scenario


def _rows(path):
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def _files(directory):
    return {
        path.relative_to(directory): path.read_bytes()
        for path in directory.rglob("*")
        if path.is_file()
    }


def test_published_cohort_matches_disruption_and_evidence_design():
    source = load_scenario(BUNDLED_SCENARIOS["flood-v1"])
    evidence = load_observations(source, FLOOD_OBSERVATIONS)
    assert SEEDS == tuple(range(42, 52))
    for variant, event_types in VARIANTS.items():
        scenario, observations = _case(source, evidence, variant, 51)
        assert {event.type for event in scenario.events} == set(event_types)
        assert scenario.seed == 51
        assert (
            scenario.edges,
            scenario.teams,
            scenario.incidents,
            scenario.facilities,
        ) == (
            source.edges,
            source.teams,
            source.incidents,
            source.facilities,
        )
        assert observations.scenario_id == scenario.id
        assert ("obs-03" in {item.id for item in observations.observations}) == (
            variant == "combined"
        )


def test_cli_offline_benchmark_exports_exact_reproduction(tmp_path, monkeypatch):
    provider_calls = []

    def unexpected(*args):
        provider_calls.append(args)
        raise AssertionError("An offline experiment called a model")

    monkeypatch.setenv("LLM_MODE", "hosted")
    monkeypatch.setattr(Endpoint, "generate", unexpected)
    first, second = tmp_path / "first", tmp_path / "second"
    args = ["benchmark", "--variant", "combined", "--seed", "42", "--output-dir"]
    assert main([*args, str(first)]) == main([*args, str(second)]) == 0
    assert _files(first) == _files(second)
    assert main([*args, str(first)]) == 1
    assert _files(first) == _files(second)
    assert provider_calls == []

    experiment = json.loads((first / "experiment.json").read_text(encoding="utf-8"))
    metrics = _rows(first / "metrics.csv")
    pairs = _rows(first / "paired-differences.csv")
    assert experiment["cohort"] == COHORT
    assert experiment["summary"] == {
        "cases": 1,
        "runs": 4,
        "paired_comparisons": 4,
        "live_calls_attempted": 0,
        "hard_constraint_violations": 0,
        "effective_cohorts": {"offline": 4},
    }
    assert len({row["scenario_sha256"] for row in metrics}) == 1
    assert len({row["observations_sha256"] for row in metrics}) == 1
    assert len(pairs) == 4
    assert (
        next(row for row in pairs if row["reference"] == "rules")["changed_assignments"]
        == "0"
    )
    assert any(
        row["reason"] == "conflicting_urgency"
        for row in _rows(first / "failure-cases.csv")
    )
    assert _rows(first / "priority-changes.csv")
    assert (first / "report.html").is_file()
    assert not (first / "timing.csv").exists()
    for row in metrics:
        folder = first / "runs" / "combined" / "42" / row["arm"]
        assert len(_rows(folder / "results.csv")) == 20
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        assert manifest["scenario_sha256"] == row["scenario_sha256"]


def test_benchmark_rejects_unpublished_or_duplicate_inputs(tmp_path):
    for selection in (
        ["--seed", "52"],
        ["--seed", "42", "--seed", "42"],
        ["--variant", "other"],
    ):
        assert (
            main(["benchmark", "--output-dir", str(tmp_path / "invalid"), *selection])
            == 1
        )
    assert not (tmp_path / "invalid").exists()


def test_assignment_audit_checks_applied_routes_from_trace():
    scenario = load_scenario(BUNDLED_SCENARIOS["flood-v1"])
    result = run_simulation(scenario)
    audit = audit_assignments(scenario, result)
    assert audit.issues == ()
    assert 0 < audit.assigned_team_minutes <= audit.available_team_minutes
    position = next(
        index
        for index, event in enumerate(result.timeline)
        if event.type == "assignment_started"
    )
    event = result.timeline[position]
    broken = replace(
        event, details=event.details | {"approach_edges": ("missing-edge",)}
    )
    mutated = replace(
        result,
        timeline=(
            *result.timeline[:position],
            broken,
            *result.timeline[position + 1 :],
        ),
    )
    assert any(
        issue.code == "unknown_edge"
        for issue in audit_assignments(scenario, mutated).issues
    )


def test_assignment_audit_detects_impossible_completion_and_missing_scenario_event():
    scenario = load_scenario(BUNDLED_SCENARIOS["flood-v1"])
    result = run_simulation(scenario)
    start = next(
        event for event in result.timeline if event.type == "assignment_started"
    )
    incident_id = start.details["incident_id"]
    end = next(
        event
        for event in result.timeline
        if event.type == "assignment_completed"
        and event.details["incident_id"] == incident_id
    )
    events = [event for event in result.timeline if event is not end]
    events.insert(events.index(start) + 1, replace(end, minute=start.minute))
    events.pop(
        next(
            index
            for index, event in enumerate(events)
            if event.type == "scenario_event"
        )
    )
    corrupted = replace(result, timeline=tuple(events))
    codes = {issue.code for issue in audit_assignments(scenario, corrupted).issues}
    assert {"invalid_completion_minute", "missing_scenario_event"} <= codes

    wrong_total = replace(result, summary=replace(result.summary, served_demand=0))
    assert "summary_trace_mismatch" in {
        issue.code for issue in audit_assignments(scenario, wrong_total).issues
    }


def test_opt_in_ollama_is_separated_and_timed(tmp_path, monkeypatch):
    calls = []

    def mock_generate(endpoint, payload, schema):
        assert endpoint.provider == "ollama"
        calls.append(payload["stage"])
        if len(calls) > 2:
            raise ProviderFailure("timeout")
        return ProviderReply(
            json.dumps(
                {
                    "snapshot_id": payload["snapshot_id"],
                    "incident_ids": payload["allowed_incident_ids"],
                }
            ),
            "synthetic-test-model",
        )

    monkeypatch.setenv("OLLAMA_MODEL", "synthetic-test-model")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    monkeypatch.setattr(Endpoint, "generate", mock_generate)
    output = tmp_path / "with-ollama"
    summary = run_benchmark(
        output, variants=("combined",), seeds=(42,), timing=True, include_ollama=True
    )
    assert summary["live_calls_attempted"] == len(calls)
    assert summary["effective_cohorts"] == {"offline": 4, "live_with_fallback": 1}
    timing = _rows(output / "timing.csv")
    assert {row["component"] for row in timing} == {"provider", "solver", "simulation"}
    assert all(
        row["arm"] == "ollama" for row in timing if row["component"] == "provider"
    )
    assert len([row for row in timing if row["component"] == "provider"]) == len(calls)

    source = output / "runs" / "combined" / "42" / "ollama"
    replay = tmp_path / "archived-ollama-replay"
    count = len(calls)
    assert main(["replay-agent", str(source), "--output-dir", str(replay)]) == 0
    assert len(calls) == count
    assert (replay / "results.csv").read_bytes() == (
        source / "results.csv"
    ).read_bytes()
    replay_manifest = json.loads((replay / "manifest.json").read_text(encoding="utf-8"))
    assert replay_manifest["agent"]["requested_mode"] == "replay"
    assert replay_manifest["agent"]["live_calls_attempted"] == 0

    trace_file = source / "results.json"
    archived = json.loads(trace_file.read_text(encoding="utf-8"))
    decision = next(
        event for event in archived["timeline"] if event["type"] == "agent_decision"
    )
    decision["details"]["snapshot_id"] = "0" * 64
    trace_file.write_text(json.dumps(archived), encoding="utf-8")
    refused = tmp_path / "mismatched-replay"
    assert main(["replay-agent", str(source), "--output-dir", str(refused)]) == 1
    assert not refused.exists()
