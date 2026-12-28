from dataclasses import asdict
from time import monotonic
from typing import Annotated, Self

from pydantic import Field, model_validator

from .engine import AGENT_STRATEGY, RunTimeLimit, Strategy, run_simulation
from .exports import result_csv, run_manifest
from .scenarios import check_json_keys
from .schema import Scenario, ScenarioInput

BROWSER_RUN_SECONDS = 20
MAX_RUN_BYTES = 321 * 1024


class BrowserRunRequest(ScenarioInput):
    scenario: Scenario
    strategies: Annotated[list[Strategy], Field(min_length=1, max_length=3)]
    observations_json: str | None = None
    use_fixture_observations: bool = False

    @model_validator(mode="after")
    def validate_selection(self) -> Self:
        if len(self.strategies) != len(set(self.strategies)):
            raise ValueError("Select each strategy at most once")
        if (
            self.observations_json is not None or self.use_fixture_observations
        ) and AGENT_STRATEGY not in self.strategies:
            raise ValueError("Observations require the agent-assisted strategy")
        if self.use_fixture_observations and (
            self.scenario.id != "flood-v1" or self.observations_json is not None
        ):
            raise ValueError("Bundled observations apply to Flood v1 only")
        return self


def execute_browser_run(request: BrowserRunRequest) -> dict:
    deadline = monotonic() + BROWSER_RUN_SECONDS
    scenario = request.scenario
    runs = {}
    advisor = None
    if AGENT_STRATEGY in request.strategies:
        from .agents import (
            FLOOD_OBSERVATIONS,
            MAX_OBSERVATION_BYTES,
            AgentAdvisor,
            Observations,
            load_observations,
            validate_observations,
        )

        if request.observations_json is not None:
            payload = request.observations_json.encode("utf-8")
            if len(payload) > MAX_OBSERVATION_BYTES:
                raise ValueError("Observations exceed the 64 KiB limit")
            check_json_keys(payload, frozenset({"scenario_id", "observations"}))
            observations = validate_observations(
                scenario, Observations.model_validate_json(payload)
            )
        else:
            observations = load_observations(
                scenario,
                FLOOD_OBSERVATIONS if request.use_fixture_observations else None,
            )
        advisor = AgentAdvisor(observations, mode="fixture")

    for strategy in request.strategies:
        agent = advisor if strategy == AGENT_STRATEGY else None
        result = run_simulation(scenario, strategy, agent=agent, deadline=deadline)
        if monotonic() >= deadline:
            raise RunTimeLimit("The local browser run exceeded its time limit")
        runs[strategy] = {
            **asdict(result),
            "manifest": run_manifest(scenario, result, strategy, agent),
            "csv": result_csv(result.incidents),
        }
    return {
        "scenario": scenario.model_dump(mode="json"),
        "runs": runs,
        "observations": advisor.observations.model_dump(mode="json")
        if advisor is not None
        else None,
    }
