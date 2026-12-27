import csv
import io
import json
from contextlib import suppress
from dataclasses import asdict, fields
from hashlib import sha256
from pathlib import Path

import networkx as nx

from .engine import BASELINE_VERSION, STRATEGY, IncidentOutcome, RunResult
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


def export_run(destination: Path, scenario: Scenario, run: RunResult) -> None:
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
        "strategy": STRATEGY,
        "baseline_version": BASELINE_VERSION,
        "networkx_version": nx.__version__,
    }
    documents = {
        "scenario.json": _json(snapshot),
        "manifest.json": _json(manifest),
        "results.json": _json(asdict(run)),
        "results.csv": _csv(run.incidents),
    }
    destination.mkdir(parents=True, exist_ok=False)
    created = []
    try:
        for filename, data in documents.items():
            path = destination / filename
            with path.open("x", encoding="utf-8", newline="") as file:
                created.append(path)
                file.write(data)
    except OSError:
        for path in created:
            with suppress(OSError):
                path.unlink(missing_ok=True)
        with suppress(OSError):
            destination.rmdir()
        raise
