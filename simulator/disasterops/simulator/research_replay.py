import json
from dataclasses import asdict
from pathlib import Path

from .agent_providers import decode_agent_json
from .agents import AgentAdvisor, RecordedDecision, load_observations
from .engine import AGENT_STRATEGY, run_simulation
from .exports import export_run, run_manifest
from .scenarios import load_scenario

MAX_ARCHIVE_JSON_BYTES = 32 * 1024 * 1024


def _read_record(path: Path) -> dict:
    with path.open("rb") as file:
        data = file.read(MAX_ARCHIVE_JSON_BYTES + 1)
    if len(data) > MAX_ARCHIVE_JSON_BYTES:
        raise ValueError("Replay archive JSON exceeds 32 MiB")
    try:
        record = decode_agent_json(data)
        if not isinstance(record, dict):
            raise TypeError("Expected a JSON object")
    except (TypeError, ValueError, RecursionError):
        raise ValueError("Invalid replay archive JSON object") from None
    return record


def replay_agent_run(source: Path, destination: Path) -> dict:
    if destination.exists():
        raise FileExistsError(destination)
    scenario = load_scenario(source / "scenario.json")
    observations = load_observations(scenario, source / "observations.json")
    manifest = _read_record(source / "manifest.json")
    archived = _read_record(source / "results.json")
    try:
        if manifest["strategy"] != AGENT_STRATEGY:
            raise ValueError("Choose an archived agent-assisted strategy directory")
        timeline = archived["timeline"]
        decisions = tuple(
            RecordedDecision.model_validate_json(
                json.dumps(
                    {
                        "minute": event["minute"],
                        "snapshot_id": event["details"]["snapshot_id"],
                        "effective_priorities": event["details"][
                            "effective_priorities"
                        ],
                    }
                )
            )
            for event in timeline
            if event["type"] == "agent_decision"
        )
        evidence_hash = manifest["agent"]["observations_sha256"]
    except (KeyError, TypeError, IndexError):
        raise ValueError("Incomplete agent-assisted replay archive") from None

    advisor = AgentAdvisor(observations, recorded_decisions=decisions)
    if advisor.manifest()["observations_sha256"] != evidence_hash:
        raise ValueError("Saved observations do not match the archived manifest")
    result = run_simulation(scenario, AGENT_STRATEGY, agent=advisor)
    current = run_manifest(scenario, result, AGENT_STRATEGY, advisor)
    if current["scenario_sha256"] != manifest.get("scenario_sha256"):
        raise ValueError("Saved scenario does not match the archived manifest")
    actual = json.loads(json.dumps(asdict(result)))
    expected_events = [event for event in timeline if event["type"] != "agent_decision"]
    actual_events = [
        event for event in actual["timeline"] if event["type"] != "agent_decision"
    ]
    if (
        len(actual["timeline"]) - len(actual_events) != len(decisions)
        or actual["summary"] != archived.get("summary")
        or actual["incidents"] != archived.get("incidents")
        or actual_events != expected_events
    ):
        raise ValueError(
            "Replay did not reproduce the archived outcomes and simulation timeline"
        )
    export_run(destination, scenario, result, AGENT_STRATEGY, agent=advisor)
    return {"matched": True, "decisions": len(decisions), "live_calls_attempted": 0}
