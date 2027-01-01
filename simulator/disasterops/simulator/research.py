from __future__ import annotations

import csv
import json
import platform
from collections import Counter
from dataclasses import asdict
from functools import partial
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from time import perf_counter

from .agent_providers import OLLAMA_PROMPT_VERSION, PROMPT_VERSION
from .agents import (
    AGENT_VERSION,
    FLOOD_OBSERVATIONS,
    Advice,
    AgentAdvisor,
    Observations,
    OllamaSelection,
    load_observations,
)
from .engine import (
    AGENT_STRATEGY,
    OPTIMIZED_STRATEGY,
    STRATEGY,
    IncidentOutcome,
    RunResult,
    Strategy,
    run_simulation,
)
from .exports import export_run
from .optimizer import OPTIMIZER_VERSION, solver_manifest
from .research_audit import audit_assignments
from .research_report import render_report
from .scenarios import BUNDLED_SCENARIOS, load_scenario
from .schema import Scenario

COHORT = "flood-research-v1"
SEEDS = tuple(range(42, 52))
VARIANTS = {
    "normal": (),
    "road-closure": ("road_status",),
    "capacity-drop": ("facility_capacity",),
    "combined": ("road_status", "facility_capacity", "team_availability"),
}
OFFLINE_ARMS = (STRATEGY, OPTIMIZED_STRATEGY, "rules", "fixture")
SOURCE_HASHES = (
    "1e84c78a4e0da6cd15e5ae59f140f5b51da4355fb8c5e5c3de74d1484104069d",
    "3cd714e2dbd1de31d1898343b2f0a3d1fa311fc6ec49250764d2aaece57cdae3",
)
INVALID_ADVICE = {
    "invalid_output",
    "invalid_response",
    "stale_snapshot",
    "duplicate_incident",
    "unknown_incident",
    "invalid_evidence",
    "unsupported_priority",
}
PAIR_METRICS = (
    "eligible_demand",
    "served_demand",
    "served_share",
    "unserved_incidents",
    "median_response_minutes",
    "p90_response_minutes",
    "team_utilization",
    "hard_constraint_violations",
)
FAILURE_FIELDS = ("variant", "seed", "arm", "minute", "incident_id", "kind", "reason")
PRIORITY_FIELDS = (
    "variant",
    "seed",
    "arm",
    "minute",
    "incident_id",
    "original_urgency",
    "urgency",
    "evidence_ids",
    "rationale",
)


def _digest(value: object) -> str:
    return sha256(
        json.dumps(
            value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode()
    ).hexdigest()


def _json(path: Path, data: dict) -> None:
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def _csv(path: Path, rows: list[dict], fields: tuple | list) -> None:
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def _share(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def _append_timing(
    rows: list[dict], context: dict, component: str, operation: str, seconds: float
) -> None:
    rows.append(
        context | {"component": component, "operation": operation, "seconds": seconds}
    )


def _case(
    source: Scenario, evidence: Observations, variant: str, seed: int
) -> tuple[Scenario, Observations]:
    scenario = Scenario.model_validate(
        source.model_dump()
        | {
            "id": f"flood-v1-{variant}",
            "seed": seed,
            "events": [
                event.model_dump()
                for event in source.events
                if event.type in VARIANTS[variant]
            ],
        }
    )
    observations = Observations.model_validate(
        evidence.model_dump()
        | {
            "scenario_id": scenario.id,
            "observations": tuple(
                item.model_dump()
                for item in evidence.observations
                if variant == "combined" or item.id != "obs-03"
            ),
        }
    )
    return scenario, observations


def _effective_cohort(
    arm: str, accepted: Counter, fallbacks: int, live_calls: int
) -> str:
    if arm != "ollama":
        return "offline"
    if accepted["ollama"]:
        return "live_with_fallback" if fallbacks else "live"
    if live_calls or fallbacks:
        return "fallback_only"
    return "not_invoked"


def _analyze(
    scenario: Scenario,
    result: RunResult,
    case: dict,
    arm: str,
    failures: list[dict],
    priorities: list[dict],
) -> dict:
    context = {"variant": case["variant"], "seed": scenario.seed, "arm": arm}

    def failure(minute: int, kind: str, reason: str, incident_id: str = "") -> None:
        failures.append(
            context
            | {
                "minute": minute,
                "incident_id": incident_id,
                "kind": kind,
                "reason": reason,
            }
        )

    audit = audit_assignments(scenario, result)
    for issue in audit.issues:
        failure(
            issue.minute, "applied_assignment_violation", issue.code, issue.incident_id
        )

    original_urgency = {item.id: item.urgency for item in scenario.incidents}
    solver_status: Counter[str] = Counter()
    accepted: Counter[str] = Counter()
    reasons: Counter[str] = Counter()
    evidence_ids: set[str] = set()
    conflict_flags = invalid = rejected = agent_fallbacks = solver_fallbacks = (
        repairs
    ) = live_calls = 0
    priority_start = len(priorities)
    for event in result.timeline:
        data = event.details
        if event.type == "incident_unserved":
            reasons[data["reason"]] += 1
            failure(event.minute, "unserved", data["reason"], data["incident_id"])
        elif event.type == "assignment_interrupted":
            failure(event.minute, "interrupted", data["reason"], data["incident_id"])
        elif event.type == "optimizer_decision":
            solver_status[data["status"]] += 1
            repairs += data["dead_end_repair"] is not None
            rejected += bool(data["validation_issues"])
            if data["fallback_reason"]:
                solver_fallbacks += 1
                failure(event.minute, "solver_fallback", data["fallback_reason"])
            for issue in data["validation_issues"]:
                failure(
                    event.minute,
                    "rejected_candidate",
                    issue["code"],
                    issue["incident_id"],
                )
        elif event.type == "agent_decision":
            live_calls += data["live_calls_attempted"]
            for incident_id, flag in data["evidence_flags"].items():
                conflict_flags += flag == "conflicting_urgency"
                failure(event.minute, "evidence_flag", flag, incident_id)
            for attempt in data["attempts"]:
                status = attempt["status"]
                if status == "accepted":
                    accepted[attempt["provider"]] += 1
                elif status != "no_supported_advice":
                    invalid += status in INVALID_ADVICE
                    agent_fallbacks += status == "fallback"
                    failure(
                        event.minute,
                        "agent_stage",
                        f"{attempt['stage']}/{attempt['provider']}/{status}",
                    )
            for item in data["effective_priorities"]:
                evidence_ids.update(item["evidence_ids"])
                priorities.append(
                    context
                    | item
                    | {
                        "minute": event.minute,
                        "original_urgency": original_urgency[item["incident_id"]],
                        "evidence_ids": "|".join(item["evidence_ids"]),
                    }
                )

    summary = result.summary
    return (
        case
        | context
        | asdict(summary)
        | {
            "effective_cohort": _effective_cohort(
                arm, accepted, agent_fallbacks, live_calls
            ),
            "served_share": _share(summary.served_demand, summary.eligible_demand),
            "assigned_team_minutes": audit.assigned_team_minutes,
            "available_team_minutes": audit.available_team_minutes,
            "team_utilization": _share(
                audit.assigned_team_minutes, audit.available_team_minutes
            ),
            "hard_constraint_violations": len(audit.issues),
            "unserved_reasons": json.dumps(reasons, sort_keys=True),
            "solver_statuses": json.dumps(solver_status, sort_keys=True),
            "solver_fallbacks": solver_fallbacks,
            "rejected_batches": rejected,
            "dead_end_repairs": repairs,
            "priority_changes": len(priorities) - priority_start,
            "supported_evidence_ids": len(evidence_ids),
            "conflicting_evidence_flags": conflict_flags,
            "accepted_stages": json.dumps(accepted, sort_keys=True),
            "invalid_advice": invalid,
            "agent_fallbacks": agent_fallbacks,
            "live_calls_attempted": live_calls,
        }
    )


def _assignment(outcome: IncidentOutcome) -> tuple:
    return (
        outcome.status,
        outcome.team_id,
        outcome.facility_id,
        outcome.assigned_minute,
        outcome.approach_edges,
        outcome.onward_edges,
    )


def _compare(
    case: dict, rows: dict[str, dict], results: dict[str, RunResult]
) -> list[dict]:
    comparisons = []
    for arm, reference in (
        (OPTIMIZED_STRATEGY, STRATEGY),
        ("rules", OPTIMIZED_STRATEGY),
        ("fixture", OPTIMIZED_STRATEGY),
        ("fixture", "rules"),
        ("ollama", OPTIMIZED_STRATEGY),
        ("ollama", "rules"),
    ):
        if arm not in rows:
            continue
        left, right = rows[arm], rows[reference]
        changed = sum(
            _assignment(a) != _assignment(b)
            for a, b in zip(
                results[arm].incidents, results[reference].incidents, strict=True
            )
        )
        comparisons.append(
            case
            | {
                "arm": arm,
                "reference": reference,
                "effective_cohort": left["effective_cohort"],
                "changed_assignments": changed,
                **{
                    f"delta_{metric}": left[metric] - right[metric]
                    if left[metric] is not None and right[metric] is not None
                    else None
                    for metric in PAIR_METRICS
                },
            }
        )
    return comparisons


def run_benchmark(
    destination: Path,
    *,
    variants: tuple[str, ...] = tuple(VARIANTS),
    seeds: tuple[int, ...] = SEEDS,
    timing: bool = False,
    include_ollama: bool = False,
) -> dict:
    if (
        not variants
        or not set(variants) <= VARIANTS.keys()
        or len(set(variants)) != len(variants)
    ):
        raise ValueError("Select unique published benchmark variants")
    if not seeds or not set(seeds) <= set(SEEDS) or len(set(seeds)) != len(seeds):
        raise ValueError("Select unique published seeds from 42 to 51")
    variants = tuple(item for item in VARIANTS if item in variants)
    seeds = tuple(sorted(seeds))
    source = load_scenario(BUNDLED_SCENARIOS["flood-v1"])
    evidence = load_observations(source, FLOOD_OBSERVATIONS)
    if (
        tuple(_digest(item.model_dump(mode="json")) for item in (source, evidence))
        != SOURCE_HASHES
    ):
        raise ValueError(
            f"Frozen inputs changed for {COHORT}. Define a new cohort before benchmarking."
        )

    arms = (*OFFLINE_ARMS, "ollama") if include_ollama else OFFLINE_ARMS
    destination.mkdir(parents=True, exist_ok=False)
    metrics: list[dict] = []
    paired: list[dict] = []
    failures: list[dict] = []
    priorities: list[dict] = []
    timings: list[dict] = []
    cases: list[dict] = []
    delays: dict[tuple[str, str, str], list[int]] = {}
    effective_models: Counter[str] = Counter()

    for variant in variants:
        for seed in seeds:
            scenario, observations = _case(source, evidence, variant, seed)
            obs_data = observations.model_dump(mode="json")
            case = {
                "variant": variant,
                "seed": seed,
                "scenario_id": scenario.id,
                "scenario_sha256": _digest(scenario.model_dump(mode="json")),
                "observations_sha256": _digest(obs_data),
            }
            cases.append(case)
            folder = destination / "runs" / variant / str(seed)
            folder.mkdir(parents=True)
            _json(folder / "observations.json", obs_data)
            rows: dict[str, dict] = {}
            results: dict[str, RunResult] = {}
            for arm in arms:
                strategy: Strategy = STRATEGY if arm == STRATEGY else OPTIMIZED_STRATEGY
                agent = None
                timing_context = {"variant": variant, "seed": seed, "arm": arm}

                callback = (
                    partial(_append_timing, timings, timing_context) if timing else None
                )
                if arm in {"rules", "fixture", "ollama"}:
                    strategy = AGENT_STRATEGY
                    agent = AgentAdvisor(observations, arm, record_timing=callback)
                start = perf_counter()
                result = run_simulation(
                    scenario, strategy, agent=agent, record_timing=callback
                )
                if callback:
                    callback("simulation", "run", perf_counter() - start)
                export_run(folder / arm, scenario, result, strategy, agent=agent)
                row = _analyze(scenario, result, case, arm, failures, priorities)
                metrics.append(row)
                rows[arm], results[arm] = row, result
                delays.setdefault((variant, arm, row["effective_cohort"]), []).extend(
                    item.response_delay_minutes
                    for item in result.incidents
                    if item.status == "served"
                    and item.response_delay_minutes is not None
                )
                for event in result.timeline:
                    if event.type == "agent_decision":
                        effective_models.update(
                            f"{attempt['provider']}:{attempt['model'] or 'none'}"
                            for attempt in event.details["attempts"]
                            if attempt["status"] == "accepted"
                        )
            paired.extend(_compare(case, rows, results))

    _csv(destination / "metrics.csv", metrics, list(metrics[0]))
    _csv(destination / "paired-differences.csv", paired, list(paired[0]))
    _csv(destination / "failure-cases.csv", failures, FAILURE_FIELDS)
    _csv(destination / "priority-changes.csv", priorities, PRIORITY_FIELDS)
    if timing:
        _csv(
            destination / "timing.csv",
            timings,
            ("variant", "seed", "arm", "component", "operation", "seconds"),
        )
    command = "python -m disasterops.simulator benchmark --output-dir artifacts/flood-research-replay"
    if variants != tuple(VARIANTS):
        command += "".join(f" --variant {variant}" for variant in variants)
    if seeds != SEEDS:
        command += "".join(f" --seed {seed}" for seed in seeds)
    if include_ollama:
        command += " --include-ollama"
    (destination / "report.html").write_text(
        render_report(metrics, paired, delays, command), encoding="utf-8", newline="\n"
    )

    summary = {
        "cases": len(cases),
        "runs": len(metrics),
        "paired_comparisons": len(paired),
        "live_calls_attempted": sum(row["live_calls_attempted"] for row in metrics),
        "hard_constraint_violations": sum(
            row["hard_constraint_violations"] for row in metrics
        ),
        "effective_cohorts": dict(Counter(row["effective_cohort"] for row in metrics)),
    }
    module_dir = Path(__file__).parent
    _json(
        destination / "experiment.json",
        {
            "schema_version": 1,
            "cohort": COHORT,
            "status": "complete",
            "variants": variants,
            "seeds": seeds,
            "arms": arms,
            "cases": cases,
            "summary": summary,
            "reproduce": command,
            "timing_in_separate_file": timing,
            "source_scenario_sha256": SOURCE_HASHES[0],
            "source_observations_sha256": SOURCE_HASHES[1],
            "event_types_by_variant": {
                variant: VARIANTS[variant] for variant in variants
            },
            "conflicting_observation_in_combined_only": "obs-03",
            "simulator_source_sha256": _digest(
                {
                    path.name: path.read_text(encoding="utf-8")
                    for path in sorted(module_dir.glob("*.py"))
                }
            ),
            "python": platform.python_version(),
            "dependencies": {
                name: version(name)
                for name in ("networkx", "ortools", "pydantic", "langgraph", "httpx")
            },
            "optimizer_version": OPTIMIZER_VERSION,
            "solver": solver_manifest(),
            "agent_version": AGENT_VERSION,
            "prompt_version": PROMPT_VERSION,
            "advice_schema_sha256": _digest(Advice.model_json_schema()),
            **(
                {
                    "ollama_prompt_version": OLLAMA_PROMPT_VERSION,
                    "ollama_selection_schema_sha256": _digest(
                        OllamaSelection.model_json_schema()
                    ),
                }
                if include_ollama
                else {}
            ),
            "effective_stage_models": dict(effective_models),
        },
    )
    return summary
