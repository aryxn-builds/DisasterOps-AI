import json
import os
from dataclasses import dataclass, field
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from time import perf_counter
from typing import Annotated, Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context
from pydantic import BaseModel, ConfigDict, Field

from .agent_providers import (
    LIVE_CALL_LIMIT,
    MODES,
    OLLAMA_PROMPT_VERSION,
    Endpoint,
    ProviderFailure,
    configured_endpoints,
    decode_agent_json,
)
from .engine import TimingRecorder
from .planning import IncidentOptions, PlanningSnapshot
from .scenarios import BUNDLED_SCENARIOS
from .schema import Identifier, Minute, Scenario, Urgency

AGENT_VERSION = 2
EVIDENCE_MAX_AGE = 30
MAX_RECOMMENDATIONS = 12
MAX_REFERENCES = 8
MAX_OBSERVATION_BYTES = 64 * 1024
FLOOD_OBSERVATIONS = BUNDLED_SCENARIOS["flood-v1"].with_name(
    "flood-v1-observations.json"
)
URGENCY_RANK = {"routine": 0, "urgent": 1, "critical": 2}
NEXT_URGENCY: dict[Urgency, Urgency] = {"routine": "urgent", "urgent": "critical"}


class AgentRecord(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        frozen=True,
        revalidate_instances="always",
        hide_input_in_errors=True,
    )


class Observation(AgentRecord):
    id: Identifier
    incident_id: Identifier
    minute: Minute
    urgency: Urgency | None


class Observations(AgentRecord):
    schema_version: Annotated[int, Field(ge=1, le=1)] = 1
    scenario_id: Identifier
    observations: Annotated[tuple[Observation, ...], Field(max_length=256)] = ()


class Recommendation(AgentRecord):
    incident_id: Identifier
    urgency: Urgency
    evidence_ids: Annotated[
        tuple[Identifier, ...], Field(min_length=1, max_length=MAX_REFERENCES)
    ]
    rationale: Literal["fresh-consistent-observations"]


class Advice(AgentRecord):
    snapshot_id: str
    recommendations: Annotated[
        tuple[Recommendation, ...], Field(max_length=MAX_RECOMMENDATIONS)
    ]


class OllamaSelection(AgentRecord):
    snapshot_id: Annotated[str, Field(pattern=r"^[a-f0-9]{16}$")]
    incident_ids: Annotated[
        tuple[Identifier, ...], Field(max_length=MAX_RECOMMENDATIONS)
    ]


class RecordedDecision(AgentRecord):
    minute: Minute
    snapshot_id: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    effective_priorities: Annotated[
        tuple[Recommendation, ...], Field(max_length=MAX_RECOMMENDATIONS)
    ]


class IncidentEvidence(AgentRecord):
    incident_id: Identifier
    urgency: Urgency
    observations: tuple[Observation, ...]
    flag: Literal["missing_urgency", "conflicting_urgency"] | None


class RouteAssessment(AgentRecord):
    incident_id: Identifier
    eligible_team_ids: tuple[Identifier, ...]
    eligible_facility_ids: tuple[Identifier, ...]
    minimum_approach_minutes: int
    minimum_onward_minutes: int


class Attempt(TypedDict):
    stage: str
    provider: str
    model: str | None
    status: str


class AgentState(TypedDict, total=False):
    snapshot_id: str
    evidence: tuple[IncidentEvidence, ...]
    routes: tuple[RouteAssessment, ...]
    allowed: tuple[Recommendation, ...]
    intelligence: tuple[Recommendation, ...]
    selected: tuple[Recommendation, ...]
    attempts: list[Attempt]


def _digest(data: object) -> str:
    payload = json.dumps(data, sort_keys=True, separators=(",", ":"))
    return sha256(payload.encode("utf-8")).hexdigest()


def load_observations(scenario: Scenario, path: Path | None) -> Observations:
    if path is None:
        return Observations(scenario_id=scenario.id)
    with path.open("rb") as source:
        raw = source.read(MAX_OBSERVATION_BYTES + 1)
    if len(raw) > MAX_OBSERVATION_BYTES:
        raise ValueError("Observations exceed the 64 KiB limit")
    try:
        decode_agent_json(raw)
        batch = Observations.model_validate_json(raw)
    except (ValueError, RecursionError):
        raise ValueError("Invalid observations JSON or schema") from None
    return validate_observations(scenario, batch)


def validate_observations(scenario: Scenario, batch: Observations) -> Observations:
    """Validate the evidence before it is available to any planning tick."""
    try:
        batch = Observations.model_validate(batch)
    except ValueError:
        raise ValueError("Invalid observations schema") from None
    if batch.scenario_id != scenario.id:
        raise ValueError("Observations do not match the scenario ID")
    arrivals = {item.id: item.arrival_minute for item in scenario.incidents}
    seen: set[str] = set()
    for item in batch.observations:
        if item.id in seen or item.incident_id not in arrivals:
            raise ValueError("Observations contain a duplicate ID or unknown incident")
        if not arrivals[item.incident_id] <= item.minute <= scenario.horizon_minutes:
            raise ValueError(
                "Observation minute is outside its incident's scenario window"
            )
        seen.add(item.id)
    return batch


def _validate_reply(
    raw: str, snapshot_id: str, allowed: tuple[Recommendation, ...]
) -> tuple[tuple[Recommendation, ...], str]:
    try:
        decode_agent_json(raw)
        reply = Advice.model_validate_json(raw)
    except (ValueError, RecursionError):
        return (), "invalid_output"
    if reply.snapshot_id != snapshot_id:
        return (), "stale_snapshot"
    allowed_by_id = {item.incident_id: item for item in allowed}
    proposals = {item.incident_id: item for item in reply.recommendations}
    if len(proposals) != len(reply.recommendations):
        return (), "duplicate_incident"
    for item in proposals.values():
        expected = allowed_by_id.get(item.incident_id)
        if expected is None:
            return (), "unknown_incident"
        if sorted(item.evidence_ids) != list(expected.evidence_ids):
            return (), "invalid_evidence"
        if item.urgency != expected.urgency:
            return (), "unsupported_priority"
    return tuple(item for item in allowed if item.incident_id in proposals), "accepted"


def _validate_selection(
    raw: str, snapshot_id: str, allowed: tuple[Recommendation, ...]
) -> tuple[tuple[Recommendation, ...], str]:
    try:
        decode_agent_json(raw)
        reply = OllamaSelection.model_validate_json(raw)
    except (ValueError, RecursionError):
        return (), "invalid_output"
    if reply.snapshot_id != snapshot_id:
        return (), "stale_snapshot"
    selected = set(reply.incident_ids)
    if len(selected) != len(reply.incident_ids):
        return (), "duplicate_incident"
    if not selected <= {item.incident_id for item in allowed}:
        return (), "unknown_incident"
    return tuple(item for item in allowed if item.incident_id in selected), "accepted"


@dataclass(frozen=True, init=False)
class AgentAdvisor:
    """Reusable configuration. A simulation binds evidence and owns its call budget."""

    observations: Observations = field(repr=False)
    mode: str
    endpoints: tuple[Endpoint, ...]
    live_call_limit: int
    record_timing: TimingRecorder | None = field(repr=False, compare=False)
    recorded_decisions: tuple[RecordedDecision, ...] | None = field(repr=False)

    def __init__(
        self,
        observations: Observations,
        mode: str | None = None,
        *,
        live_call_limit: int = LIVE_CALL_LIMIT,
        record_timing: TimingRecorder | None = None,
        recorded_decisions: tuple[RecordedDecision, ...] | None = None,
    ):
        mode = os.environ.get("LLM_MODE", "fixture") if mode is None else mode
        if mode not in MODES and recorded_decisions is None:
            raise ValueError(
                "LLM_MODE must be fixture, rules, ollama, gemini or hosted"
            )
        if (
            type(live_call_limit) is not int
            or not 0 <= live_call_limit <= LIVE_CALL_LIMIT
        ):
            raise ValueError(
                f"The live call limit must be an integer from 0 to {LIVE_CALL_LIMIT}"
            )
        object.__setattr__(self, "observations", observations)
        replaying = recorded_decisions is not None
        object.__setattr__(self, "mode", "replay" if replaying else mode)
        object.__setattr__(
            self, "endpoints", () if replaying else configured_endpoints(mode)
        )
        object.__setattr__(self, "live_call_limit", 0 if replaying else live_call_limit)
        object.__setattr__(self, "record_timing", record_timing)
        object.__setattr__(self, "recorded_decisions", recorded_decisions)

    def for_simulation(self, scenario: Scenario) -> "_AgentSession":
        observations = validate_observations(scenario, self.observations)
        return _AgentSession(
            self, observations, _digest(scenario.model_dump(mode="json"))
        )

    def manifest(self, *, live_calls_attempted: int = 0) -> dict:
        manifest = {
            "agent_version": AGENT_VERSION,
            "langgraph_version": version("langgraph"),
            "requested_mode": self.mode,
            "configured_models": {
                target.provider: target.safe_model for target in self.endpoints
            },
            "observations_sha256": _digest(self.observations.model_dump(mode="json")),
            "live_call_limit": self.live_call_limit,
            "live_calls_attempted": live_calls_attempted,
        }
        if self.mode == "ollama":
            manifest["ollama_prompt_version"] = OLLAMA_PROMPT_VERSION
            manifest["ollama_timeout_seconds"] = self.endpoints[0].timeout_seconds
        return manifest


class _AgentSession:
    def __init__(
        self, advisor: AgentAdvisor, observations: Observations, scenario_digest: str
    ):
        self.advisor = advisor
        self.observations = observations
        self.scenario_digest = scenario_digest
        self.remaining_calls = advisor.live_call_limit
        self.replay = (
            iter(advisor.recorded_decisions)
            if advisor.recorded_decisions is not None
            else None
        )
        graph = StateGraph(AgentState)
        graph.add_node("incident_intelligence", self._intelligence)
        graph.add_node("resource_and_route", self._resources)
        graph.add_node("rescue_coordinator", self._coordinator)
        graph.add_edge(START, "incident_intelligence")
        graph.add_edge("incident_intelligence", "resource_and_route")
        graph.add_edge("resource_and_route", "rescue_coordinator")
        graph.add_edge("rescue_coordinator", END)
        self.graph = graph.compile()

    def _ask(
        self,
        stage: str,
        state: AgentState,
        allowed: tuple[Recommendation, ...],
        context: dict,
    ) -> tuple[tuple[Recommendation, ...], list[Attempt]]:
        if not allowed:
            return (), [
                {
                    "stage": stage,
                    "provider": "rules",
                    "model": None,
                    "status": "no_supported_advice",
                }
            ]
        if self.advisor.mode == "rules":
            return allowed, [
                {
                    "stage": stage,
                    "provider": "rules",
                    "model": None,
                    "status": "accepted",
                }
            ]
        stage_snapshot = _digest((state["snapshot_id"], stage))
        payload = {
            "stage": stage,
            "snapshot_id": stage_snapshot,
            "allowed_recommendations": [
                item.model_dump(mode="json") for item in allowed
            ],
            **context,
        }
        if self.advisor.mode == "fixture":
            raw = Advice(
                snapshot_id=stage_snapshot, recommendations=allowed
            ).model_dump_json()
            selected, status = _validate_reply(raw, stage_snapshot, allowed)
            return selected, [
                {
                    "stage": stage,
                    "provider": "fixture",
                    "model": "deterministic-v1",
                    "status": status,
                }
            ]
        attempts: list[Attempt] = []
        for endpoint in self.advisor.endpoints:
            status = endpoint.configuration_issue
            selected = ()
            if status is None and not self.remaining_calls:
                status = "budget_exhausted"
            if status is None:
                self.remaining_calls -= 1
                local = endpoint.provider == "ollama"
                token = stage_snapshot[:16] if local else stage_snapshot
                request = (
                    {
                        "stage": stage,
                        "snapshot_id": token,
                        "allowed_incident_ids": [item.incident_id for item in allowed],
                        **context,
                    }
                    if local
                    else payload
                )
                response_schema = OllamaSelection if local else Advice
                validate = _validate_selection if local else _validate_reply
                record_timing = self.advisor.record_timing
                started = perf_counter() if record_timing else None
                reply = None
                try:
                    reply = endpoint.generate(
                        request, response_schema.model_json_schema()
                    )
                except ProviderFailure as error:
                    status = error.code
                finally:
                    if record_timing and started is not None:
                        record_timing(
                            "provider",
                            f"{endpoint.provider}/{stage}",
                            perf_counter() - started,
                        )
                if reply is not None:
                    selected, status = validate(reply.content, token, allowed)
            attempts.append(
                {
                    "stage": stage,
                    "provider": endpoint.provider,
                    "model": endpoint.safe_model,
                    "status": status,
                }
            )
            if status == "accepted":
                return selected, attempts
        attempts.append(
            {
                "stage": stage,
                "provider": "base_priorities",
                "model": None,
                "status": "fallback",
            }
        )
        return (), attempts

    def _intelligence(self, state: AgentState) -> dict:
        supported = {item.incident_id for item in state["allowed"]}
        selected, attempts = self._ask(
            "incident_intelligence",
            state,
            state["allowed"],
            {
                "evidence": [
                    item.model_dump(mode="json")
                    for item in state["evidence"]
                    if item.incident_id in supported
                ],
            },
        )
        return {"intelligence": selected, "attempts": attempts}

    @staticmethod
    def _resources(state: AgentState) -> dict:
        selected = {item.incident_id for item in state["intelligence"]}
        return {
            "routes": tuple(
                item for item in state["routes"] if item.incident_id in selected
            )
        }

    def _coordinator(self, state: AgentState) -> dict:
        selected, attempts = self._ask(
            "rescue_coordinator",
            state,
            state["intelligence"],
            {
                "route_assessments": [
                    item.model_dump(mode="json") for item in state["routes"]
                ],
            },
        )
        return {"selected": selected, "attempts": [*state["attempts"], *attempts]}

    def advise(
        self, snapshot: PlanningSnapshot, options: tuple[IncidentOptions, ...]
    ) -> tuple[dict[str, Urgency], dict]:
        eligible = {item.incident.id: item for item in options}
        observations: dict[str, list[Observation]] = {}
        stale_ids = []
        for item in sorted(self.observations.observations, key=lambda item: item.id):
            if item.incident_id not in eligible or item.minute > snapshot.minute:
                continue
            if snapshot.minute - item.minute > EVIDENCE_MAX_AGE:
                stale_ids.append(item.id)
            else:
                observations.setdefault(item.incident_id, []).append(item)
        evidence = []
        allowed = []
        routes = []
        for incident_id, reports in observations.items():
            option = eligible[incident_id]
            urgency = option.incident.urgency
            reported = {item.urgency for item in reports}
            flag = (
                "missing_urgency"
                if None in reported
                else "conflicting_urgency"
                if len(reported) > 1
                else None
            )
            cited = tuple(reports[:MAX_REFERENCES])
            evidence.append(
                IncidentEvidence(
                    incident_id=incident_id,
                    urgency=urgency,
                    observations=cited,
                    flag=flag,
                )
            )
            next_urgency = NEXT_URGENCY.get(urgency)
            signal = reports[0].urgency
            if (
                flag
                or not next_urgency
                or signal is None
                or URGENCY_RANK[signal] <= URGENCY_RANK[urgency]
                or len(allowed) >= MAX_RECOMMENDATIONS
            ):
                continue
            allowed.append(
                Recommendation(
                    incident_id=incident_id,
                    urgency=next_urgency,
                    evidence_ids=tuple(item.id for item in cited),
                    rationale="fresh-consistent-observations",
                )
            )
            routes.append(
                RouteAssessment(
                    incident_id=incident_id,
                    eligible_team_ids=tuple(
                        item.identifier for item in option.approaches
                    ),
                    eligible_facility_ids=tuple(
                        item.identifier for item in option.destinations
                    ),
                    minimum_approach_minutes=option.approaches[0].route.minutes,
                    minimum_onward_minutes=option.destinations[0].route.minutes,
                )
            )
        snapshot_id = _digest(
            {
                "scenario_id": self.observations.scenario_id,
                "scenario_sha256": self.scenario_digest,
                "minute": snapshot.minute,
                "seed": snapshot.seed,
                "horizon": snapshot.horizon,
                "evidence": [item.model_dump(mode="json") for item in evidence],
                "routes": [item.model_dump(mode="json") for item in routes],
                "closed_edges": sorted(snapshot.closed),
                "pending_incidents": sorted(snapshot.pending),
                "teams": {
                    key: (state.node_id, state.available, key in snapshot.busy)
                    for key, state in snapshot.teams.items()
                },
                "remaining_capacity": {
                    key: state.remaining for key, state in snapshot.facilities.items()
                },
            }
        )
        calls_before = self.remaining_calls
        if self.replay is None:
            with tracing_context(enabled=False):
                state = self.graph.invoke(
                    {
                        "snapshot_id": snapshot_id,
                        "evidence": tuple(evidence),
                        "allowed": tuple(allowed),
                        "routes": tuple(routes),
                    }
                )
            selected = state["selected"]
            attempts = state["attempts"]
            route_assessments = state["routes"]
        else:
            recorded = next(self.replay, None)
            if recorded is None or (recorded.minute, recorded.snapshot_id) != (
                snapshot.minute,
                snapshot_id,
            ):
                raise ValueError(
                    "Saved agent decision does not match the replay snapshot"
                )
            selected = recorded.effective_priorities
            allowed_by_id = {item.incident_id: item for item in allowed}
            if len({item.incident_id for item in selected}) != len(selected) or any(
                allowed_by_id.get(item.incident_id) != item for item in selected
            ):
                raise ValueError(
                    "Saved agent decision is unsupported by the replay evidence"
                )
            attempts = [
                {
                    "stage": "replay",
                    "provider": "archive",
                    "model": None,
                    "status": "accepted",
                }
            ]
            route_assessments = routes
        return {item.incident_id: item.urgency for item in selected}, {
            "snapshot_id": snapshot_id,
            "live_calls_attempted": calls_before - self.remaining_calls,
            "live_calls_remaining": self.remaining_calls,
            "attempts": attempts,
            "evidence_flags": {
                item.incident_id: item.flag for item in evidence if item.flag
            },
            "stale_evidence_ids": stale_ids,
            "effective_priorities": [item.model_dump(mode="json") for item in selected],
            "route_assessments": [
                item.model_dump(mode="json") for item in route_assessments
            ],
        }
