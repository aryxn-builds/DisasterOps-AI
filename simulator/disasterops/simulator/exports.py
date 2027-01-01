from __future__ import annotations

import csv
import io
import json
from collections import Counter
from contextlib import suppress
from dataclasses import asdict, fields
from hashlib import sha256
from pathlib import Path
from typing import TYPE_CHECKING

import networkx as nx

from .engine import (
    AGENT_STRATEGY,
    BASELINE_VERSION,
    OPTIMIZED_STRATEGY,
    STRATEGY,
    IncidentOutcome,
    RunResult,
    Strategy,
)
from .schema import Scenario

if TYPE_CHECKING:
    from .agents import AgentAdvisor


def _json(value: dict) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def result_csv(incidents: tuple[IncidentOutcome, ...]) -> str:
    file = io.StringIO(newline="")
    writer = csv.DictWriter(
        file,
        fieldnames=[field.name for field in fields(IncidentOutcome)],
        lineterminator="\n",
    )
    writer.writeheader()
    for outcome in incidents:
        writer.writerow(
            asdict(outcome)
            | {
                "approach_edges": "|".join(outcome.approach_edges),
                "onward_edges": "|".join(outcome.onward_edges),
            }
        )
    return file.getvalue()


def run_manifest(
    scenario: Scenario,
    run: RunResult,
    strategy: Strategy,
    agent: AgentAdvisor | None = None,
) -> dict:
    snapshot = scenario.model_dump(mode="json")
    canonical = json.dumps(
        snapshot, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    manifest = {
        "scenario_id": scenario.id,
        "schema_version": scenario.schema_version,
        "scenario_sha256": sha256(canonical.encode("utf-8")).hexdigest(),
        "seed": scenario.seed,
        "horizon_minutes": scenario.horizon_minutes,
        "strategy": strategy,
        "baseline_version": BASELINE_VERSION,
        "networkx_version": nx.__version__,
    }
    if strategy in (OPTIMIZED_STRATEGY, AGENT_STRATEGY):
        from .optimizer import OPTIMIZER_VERSION, solver_manifest

        manifest["optimizer_version"] = OPTIMIZER_VERSION
        manifest["solver"] = solver_manifest()
    if agent is not None:
        manifest["agent"] = agent.manifest(
            live_calls_attempted=_live_calls_attempted(run)
        )
    return manifest


def _run_documents(
    scenario: Scenario,
    run: RunResult,
    strategy: Strategy,
    agent: AgentAdvisor | None = None,
) -> dict[str, str]:
    documents = {
        "scenario.json": _json(scenario.model_dump(mode="json")),
        "manifest.json": _json(run_manifest(scenario, run, strategy, agent)),
        "results.json": _json(asdict(run)),
        "results.csv": result_csv(run.incidents),
    }
    if agent is not None:
        documents["observations.json"] = _json(
            agent.observations.model_dump(mode="json")
        )
    return documents


def _write_documents(destination: Path, documents: dict[str, str]) -> None:
    destination.mkdir(parents=True, exist_ok=False)
    created: list[Path] = []
    directories = {destination}
    children: list[Path] = []
    try:
        for filename, data in documents.items():
            path = destination / filename
            if path.parent not in directories:
                path.parent.mkdir()
                directories.add(path.parent)
                children.append(path.parent)
            with path.open("x", encoding="utf-8", newline="") as file:
                created.append(path)
                file.write(data)
    except OSError:
        for path in created:
            with suppress(OSError):
                path.unlink(missing_ok=True)
        for directory in (*reversed(children), destination):
            with suppress(OSError):
                directory.rmdir()
        raise


def export_run(
    destination: Path,
    scenario: Scenario,
    run: RunResult,
    strategy: Strategy = STRATEGY,
    *,
    agent: AgentAdvisor | None = None,
) -> None:
    _write_documents(destination, _run_documents(scenario, run, strategy, agent))


def _optimizer_counts(run: RunResult) -> dict:
    decisions = [
        event.details for event in run.timeline if event.type == "optimizer_decision"
    ]
    return {
        "solver_status_counts": dict(Counter(item["status"] for item in decisions)),
        "fallback_count": sum(
            item["fallback_reason"] is not None for item in decisions
        ),
        "rejected_batches": sum(bool(item["validation_issues"]) for item in decisions),
        "dead_end_repairs": sum(
            item["dead_end_repair"] is not None for item in decisions
        ),
    }


def _delta(current: dict, reference: dict) -> dict:
    return {
        key: value - reference[key]
        if value is not None and reference[key] is not None
        else None
        for key, value in current.items()
    }


def _live_calls_attempted(run: RunResult) -> int:
    return sum(
        event.details.get("live_calls_attempted", 0)
        for event in run.timeline
        if event.type == "agent_decision"
    )


def export_comparison(
    destination: Path,
    scenario: Scenario,
    baseline: RunResult,
    optimized: RunResult,
    *,
    assisted: tuple[RunResult, AgentAdvisor] | None = None,
) -> dict:
    base_summary = asdict(baseline.summary)
    optimized_summary = asdict(optimized.summary)
    comparison = {
        "scenario_id": scenario.id,
        "seed": scenario.seed,
        "strategies": {STRATEGY: base_summary, OPTIMIZED_STRATEGY: optimized_summary},
        "delta_ortools_minus_nearest_reachable": _delta(
            optimized_summary, base_summary
        ),
        **_optimizer_counts(optimized),
    }
    documents = {}
    for strategy, result in ((STRATEGY, baseline), (OPTIMIZED_STRATEGY, optimized)):
        documents.update(
            {
                f"{strategy}/{name}": contents
                for name, contents in _run_documents(scenario, result, strategy).items()
            }
        )
    if assisted is not None:
        result, agent = assisted
        agent_summary = asdict(result.summary)
        decisions = [
            event for event in result.timeline if event.type == "agent_decision"
        ]
        attempts = [
            attempt for event in decisions for attempt in event.details["attempts"]
        ]
        comparison["strategies"][AGENT_STRATEGY] = agent_summary
        comparison["delta_agent_assisted_minus_ortools"] = _delta(
            agent_summary, optimized_summary
        )
        comparison["agent"] = {
            "requested_mode": agent.mode,
            "live_calls_attempted": _live_calls_attempted(result),
            "accepted_stages_by_provider": dict(
                Counter(
                    item["provider"]
                    for item in attempts
                    if item["status"] == "accepted"
                )
            ),
            "fallback_stages": sum(item["status"] == "fallback" for item in attempts),
            "ticks_with_priority_changes": len(
                {
                    event.minute
                    for event in decisions
                    if event.details["effective_priorities"]
                }
            ),
            "optimizer": _optimizer_counts(result),
        }
        documents.update(
            {
                f"{AGENT_STRATEGY}/{name}": contents
                for name, contents in _run_documents(
                    scenario, result, AGENT_STRATEGY, agent
                ).items()
            }
        )
    documents["comparison.json"] = _json(comparison)
    _write_documents(destination, documents)
    return comparison
