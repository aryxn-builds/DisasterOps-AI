import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from pydantic import ValidationError

from .engine import OPTIMIZED_STRATEGY, STRATEGY, run_simulation
from .exports import export_comparison, export_run
from .scenarios import BUNDLED_SCENARIOS, load_scenario, validation_issues
from .schema import Scenario, ScenarioSummary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m disasterops.simulator",
        description="Inspect and validate synthetic DisasterOps scenarios locally.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="List bundled scenarios")
    commands.add_parser("schema", help="Print the versioned scenario JSON Schema")
    validate = commands.add_parser(
        "validate", help="Validate a scenario and print its summary"
    )
    validate.add_argument(
        "file", type=Path, nargs="?", default=BUNDLED_SCENARIOS["flood-v1"]
    )
    run = commands.add_parser("run", help="Run one strategy and export results")
    compare = commands.add_parser(
        "compare", help="Compare nearest reachable and OR-Tools"
    )
    for command in (run, compare):
        command.add_argument(
            "file", type=Path, nargs="?", default=BUNDLED_SCENARIOS["flood-v1"]
        )
        command.add_argument(
            "--output-dir", type=Path, help="New directory for JSON and CSV results"
        )
    run.add_argument(
        "--strategy", choices=(STRATEGY, OPTIMIZED_STRATEGY), default=STRATEGY
    )
    args = parser.parse_args(argv)

    try:
        if args.command == "list":
            output = [
                ScenarioSummary.from_scenario(load_scenario(path)).model_dump()
                for path in BUNDLED_SCENARIOS.values()
            ]
        elif args.command == "schema":
            output = Scenario.model_json_schema()
        else:
            scenario = load_scenario(args.file)
            if args.command == "validate":
                output = ScenarioSummary.from_scenario(scenario).model_dump()
            else:
                comparing = args.command == "compare"
                suffix = (
                    "-comparison"
                    if comparing
                    else "-ortools"
                    if args.strategy == OPTIMIZED_STRATEGY
                    else ""
                )
                destination = args.output_dir or Path("artifacts") / (
                    scenario.id + suffix
                )
                try:
                    if comparing:
                        baseline = run_simulation(scenario)
                        optimized = run_simulation(scenario, OPTIMIZED_STRATEGY)
                        summary = export_comparison(
                            destination, scenario, baseline, optimized
                        )
                    else:
                        result = run_simulation(scenario, args.strategy)
                        export_run(destination, scenario, result, args.strategy)
                        summary = asdict(result.summary)
                except FileExistsError:
                    print(
                        "The export directory already exists. Choose a new --output-dir.",
                        file=sys.stderr,
                    )
                    return 1
                except OSError:
                    print("Could not write simulation exports.", file=sys.stderr)
                    return 1
                output = {"output_dir": str(destination), "summary": summary}
    except ModuleNotFoundError as error:
        if error.name != "ortools":
            raise
        print(
            "OR-Tools is required for this strategy. Install the project requirements.",
            file=sys.stderr,
        )
        return 1
    except ValidationError as error:
        print(
            json.dumps({"detail": validation_issues(error)}, indent=2), file=sys.stderr
        )
        return 1
    except OSError:
        print("Scenario file could not be read.", file=sys.stderr)
        return 1
    except ValueError as error:
        print(error, file=sys.stderr)
        return 1
    print(json.dumps(output, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
