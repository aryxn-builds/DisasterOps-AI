import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from pydantic import ValidationError

from .engine import AGENT_STRATEGY, OPTIMIZED_STRATEGY, STRATEGY, run_simulation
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
        "compare",
        help="Compare nearest reachable, OR-Tools and optional agent assistance",
    )
    for command in (run, compare):
        command.add_argument(
            "file", type=Path, nargs="?", default=BUNDLED_SCENARIOS["flood-v1"]
        )
        command.add_argument(
            "--output-dir", type=Path, help="New directory for JSON and CSV results"
        )
        command.add_argument(
            "--observations",
            type=Path,
            help="Synthetic observations JSON for agent assistance",
        )
    run.add_argument(
        "--strategy",
        choices=(STRATEGY, OPTIMIZED_STRATEGY, AGENT_STRATEGY),
        default=STRATEGY,
    )
    compare.add_argument(
        "--include-agent",
        action="store_true",
        help="Include the agent-assisted strategy",
    )
    benchmark = commands.add_parser(
        "benchmark", help="Run the paired Flood research cohort"
    )
    benchmark.add_argument(
        "--output-dir",
        type=Path,
        required=True,
        help="New directory for the experiment",
    )
    benchmark.add_argument(
        "--variant", action="append", help="Published variant, repeatable"
    )
    benchmark.add_argument(
        "--seed", type=int, action="append", help="Published seed 42 to 51, repeatable"
    )
    benchmark.add_argument(
        "--timing", action="store_true", help="Record separate wall-clock timings"
    )
    benchmark.add_argument(
        "--include-ollama",
        action="store_true",
        help="Include an opt-in loopback Ollama arm",
    )
    replay = commands.add_parser(
        "replay-agent", help="Re-execute saved agent decisions offline"
    )
    replay.add_argument(
        "archive", type=Path, help="One archived agent-assisted run directory"
    )
    replay.add_argument(
        "--output-dir", type=Path, required=True, help="New directory for the replay"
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
        elif args.command == "benchmark":
            from .research import SEEDS, VARIANTS, run_benchmark

            try:
                summary = run_benchmark(
                    args.output_dir,
                    variants=tuple(args.variant or VARIANTS),
                    seeds=tuple(args.seed or SEEDS),
                    timing=args.timing,
                    include_ollama=args.include_ollama,
                )
            except FileExistsError:
                print(
                    "The experiment directory already exists. Choose a new --output-dir.",
                    file=sys.stderr,
                )
                return 1
            except OSError:
                print(
                    "Could not read benchmark inputs or write benchmark exports.",
                    file=sys.stderr,
                )
                return 1
            output = {"output_dir": str(args.output_dir), "summary": summary}
        elif args.command == "replay-agent":
            from .research_replay import replay_agent_run

            try:
                summary = replay_agent_run(args.archive, args.output_dir)
            except FileExistsError:
                print(
                    "The replay directory already exists. Choose a new --output-dir.",
                    file=sys.stderr,
                )
                return 1
            except OSError:
                print(
                    "Could not read the agent archive or write replay exports.",
                    file=sys.stderr,
                )
                return 1
            output = {"output_dir": str(args.output_dir), "summary": summary}
        else:
            scenario = load_scenario(args.file)
            if args.command == "validate":
                output = ScenarioSummary.from_scenario(scenario).model_dump()
            else:
                comparing = args.command == "compare"
                use_agent = (
                    args.include_agent if comparing else args.strategy == AGENT_STRATEGY
                )
                if args.observations and not use_agent:
                    raise ValueError(
                        "--observations requires agent-assisted strategy or --include-agent"
                    )
                if comparing:
                    suffix = "-agent-comparison" if use_agent else "-comparison"
                else:
                    suffix = "" if args.strategy == STRATEGY else f"-{args.strategy}"
                destination = args.output_dir or Path("artifacts") / (
                    scenario.id + suffix
                )
                try:
                    if destination.exists():
                        raise FileExistsError(destination)
                    agent = None
                    if use_agent:
                        from .agents import (
                            FLOOD_OBSERVATIONS,
                            AgentAdvisor,
                            load_observations,
                        )

                        observations_path = args.observations
                        if (
                            observations_path is None
                            and args.file.resolve()
                            == BUNDLED_SCENARIOS["flood-v1"].resolve()
                        ):
                            observations_path = FLOOD_OBSERVATIONS
                        try:
                            agent = AgentAdvisor(
                                load_observations(scenario, observations_path)
                            )
                        except OSError:
                            raise ValueError(
                                "Observations file could not be read"
                            ) from None
                    if comparing:
                        baseline = run_simulation(scenario)
                        optimized = run_simulation(scenario, OPTIMIZED_STRATEGY)
                        assisted = (
                            (
                                run_simulation(scenario, AGENT_STRATEGY, agent=agent),
                                agent,
                            )
                            if agent is not None
                            else None
                        )
                        summary = export_comparison(
                            destination,
                            scenario,
                            baseline,
                            optimized,
                            assisted=assisted,
                        )
                    else:
                        result = run_simulation(scenario, args.strategy, agent=agent)
                        export_run(
                            destination, scenario, result, args.strategy, agent=agent
                        )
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
        if error.name not in {"ortools", "langgraph", "langsmith", "httpx"}:
            raise
        print(
            "This strategy requires additional packages. Install the project requirements.",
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
