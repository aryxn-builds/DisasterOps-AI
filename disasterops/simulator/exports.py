import csv
import io
import json
from collections import Counter
from contextlib import suppress
from dataclasses import asdict, fields
from hashlib import sha256
from pathlib import Path

import networkx as nx

from .engine import (
    BASELINE_VERSION,
    OPTIMIZED_STRATEGY,
    STRATEGY,
    IncidentOutcome,
    RunResult,
    Strategy,
)
from .schema import Scenario


def _json(value: dict) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def _csv(incidents: tuple[IncidentOutcome, ...]) -> str:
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


def _run_documents(
    scenario: Scenario, run: RunResult, strategy: Strategy
) -> dict[str, str]:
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
    if strategy == OPTIMIZED_STRATEGY:
        from .optimizer import OPTIMIZER_VERSION, solver_manifest

        manifest["optimizer_version"] = OPTIMIZER_VERSION
        manifest["solver"] = solver_manifest()
    return {
        "scenario.json": _json(snapshot),
        "manifest.json": _json(manifest),
        "results.json": _json(asdict(run)),
        "results.csv": _csv(run.incidents),
    }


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
    destination: Path, scenario: Scenario, run: RunResult, strategy: Strategy = STRATEGY
) -> None:
    _write_documents(destination, _run_documents(scenario, run, strategy))


def export_comparison(
    destination: Path, scenario: Scenario, baseline: RunResult, optimized: RunResult
) -> dict:
    base_summary = asdict(baseline.summary)
    optimized_summary = asdict(optimized.summary)
    decisions = [
        event.details
        for event in optimized.timeline
        if event.type == "optimizer_decision"
    ]
    comparison = {
        "scenario_id": scenario.id,
        "seed": scenario.seed,
        "strategies": {STRATEGY: base_summary, OPTIMIZED_STRATEGY: optimized_summary},
        "delta_ortools_minus_nearest_reachable": {
            key: value - base_summary[key]
            if value is not None and base_summary[key] is not None
            else None
            for key, value in optimized_summary.items()
        },
        "solver_status_counts": dict(Counter(item["status"] for item in decisions)),
        "fallback_count": sum(
            item["fallback_reason"] is not None for item in decisions
        ),
        "rejected_batches": sum(bool(item["validation_issues"]) for item in decisions),
        "dead_end_repairs": sum(
            item["dead_end_repair"] is not None for item in decisions
        ),
    }
    documents = {"comparison.json": _json(comparison)}
    for strategy, result in ((STRATEGY, baseline), (OPTIMIZED_STRATEGY, optimized)):
        documents.update(
            {
                f"{strategy}/{name}": contents
                for name, contents in _run_documents(scenario, result, strategy).items()
            }
        )
    _write_documents(destination, documents)
    return comparison
