import json

import httpx
import pytest
from test_simulation_engine import make_incident, make_team, scenario

from disasterops.simulator.__main__ import main
from disasterops.simulator.agent_providers import (
    Endpoint,
    ProviderFailure,
    ProviderReply,
)
from disasterops.simulator.agents import (
    AgentAdvisor,
    Observation,
    Observations,
    load_observations,
)
from disasterops.simulator.engine import (
    AGENT_STRATEGY,
    OPTIMIZED_STRATEGY,
    run_simulation,
)


def report(identifier, incident_id, urgency, minute=0):
    return Observation(
        id=identifier, incident_id=incident_id, urgency=urgency, minute=minute
    )


def advisor(sample, *observations, mode="fixture", live_call_limit=8):
    return AgentAdvisor(
        Observations(scenario_id=sample.id, observations=observations),
        mode,
        live_call_limit=live_call_limit,
    )


def audit(run):
    return [event for event in run.timeline if event.type == "agent_decision"]


def echoed(payload, model=None):
    return ProviderReply(
        json.dumps(
            {
                "snapshot_id": payload["snapshot_id"],
                "recommendations": payload["allowed_recommendations"],
            }
        ),
        model,
    )


def selected_ids(payload, model=None):
    return ProviderReply(
        json.dumps(
            {
                "snapshot_id": payload["snapshot_id"],
                "incident_ids": payload["allowed_incident_ids"],
            }
        ),
        model,
    )


def test_fixture_advice_changes_optimizer_choice_but_keeps_incident_urgency(
    monkeypatch,
):
    sample = scenario(
        horizon_minutes=5,
        incidents=[
            make_incident("first", urgency="routine"),
            make_incident("second", urgency="routine"),
            make_incident("no-care", care_level="critical"),
        ],
    )

    def no_network(*args, **kwargs):
        pytest.fail("Fixture runs must not call providers")

    monkeypatch.setattr(Endpoint, "generate", no_network)
    base = run_simulation(sample, OPTIMIZED_STRATEGY)
    assisted = run_simulation(
        sample,
        AGENT_STRATEGY,
        agent=advisor(
            sample,
            report("support", "second", "critical"),
            report("unsupported-care", "no-care", "critical"),
        ),
    )
    assert [item.incident_id for item in base.incidents if item.status == "served"] == [
        "first"
    ]
    assert [
        item.incident_id for item in assisted.incidents if item.status == "served"
    ] == ["second"]
    second = next(item for item in assisted.incidents if item.incident_id == "second")
    assert second.urgency == "routine"
    decision = audit(assisted)[0].details
    assert decision["effective_priorities"] == [
        {
            "incident_id": "second",
            "urgency": "urgent",
            "evidence_ids": ["support"],
            "rationale": "fresh-consistent-observations",
        }
    ]
    assert decision["route_assessments"][0]["eligible_facility_ids"] == ["facility"]
    assert [item["stage"] for item in decision["attempts"]] == [
        "incident_intelligence",
        "rescue_coordinator",
    ]


def test_missing_conflicting_future_and_stale_evidence_cannot_change_priority():
    sample = scenario(
        horizon_minutes=40,
        teams=[make_team(available=False)],
        incidents=[
            make_incident(identifier, urgency="routine")
            for identifier in ("conflict", "missing", "old", "future")
        ],
        events=[
            {
                "id": "online",
                "type": "team_availability",
                "minute": 31,
                "team_id": "team",
                "available": True,
            }
        ],
    )
    simulated = run_simulation(
        sample,
        AGENT_STRATEGY,
        agent=advisor(
            sample,
            report("old-report", "old", "critical"),
            report("missing-report", "missing", None, 31),
            report("future-report", "future", "critical", 32),
            report("conflict-one", "conflict", "routine", 31),
            report("conflict-two", "conflict", "urgent", 31),
        ),
    )
    decision = audit(simulated)[0]
    assert decision.minute == 31
    assert decision.details["effective_priorities"] == []
    assert decision.details["stale_evidence_ids"] == ["old-report"]
    assert decision.details["evidence_flags"] == {
        "conflict": "conflicting_urgency",
        "missing": "missing_urgency",
    }
    assert all(
        item["status"] == "no_supported_advice" for item in decision.details["attempts"]
    )
    empty = run_simulation(sample, AGENT_STRATEGY, agent=advisor(sample))
    assert empty.incidents == run_simulation(sample, OPTIMIZED_STRATEGY).incidents


@pytest.mark.parametrize(
    ("invalid", "expected"),
    [
        ("broken", "invalid_output"),
        ("duplicate_key", "invalid_output"),
        ("prior_snapshot", "stale_snapshot"),
        ("new_incident", "unknown_incident"),
        ("other_evidence", "invalid_evidence"),
        ("unbounded_priority", "unsupported_priority"),
        ("duplicate_incident", "duplicate_incident"),
    ],
)
def test_bad_coordinator_outputs_use_unmodified_optimizer(
    monkeypatch, invalid, expected
):
    sample = scenario(incidents=[make_incident(urgency="routine")])
    monkeypatch.setenv("ALLOW_HOSTED_LLM", "true")
    monkeypatch.setenv("GEMINI_API_KEY", "synthetic-key")
    monkeypatch.setenv("GEMINI_MODEL", "mock-model")

    def generate(endpoint, payload, schema):
        reply = echoed(payload, endpoint.model)
        if payload["stage"] == "incident_intelligence":
            return reply
        result = json.loads(reply.content)
        item = result["recommendations"][0]
        if invalid == "broken":
            return ProviderReply("{not json", endpoint.model)
        if invalid == "duplicate_key":
            return ProviderReply(
                reply.content.replace(
                    '"snapshot_id":', '"snapshot_id": "discarded", "snapshot_id":', 1
                ),
                endpoint.model,
            )
        if invalid == "prior_snapshot":
            result["snapshot_id"] = "previous"
        if invalid == "new_incident":
            item["incident_id"] = "invented"
        if invalid == "other_evidence":
            item["evidence_ids"] = ["fabricated"]
        if invalid == "unbounded_priority":
            item["urgency"] = "critical"
        if invalid == "duplicate_incident":
            result["recommendations"].append(item)
        return ProviderReply(json.dumps(result), endpoint.model)

    monkeypatch.setattr(Endpoint, "generate", generate)
    run = run_simulation(
        sample,
        AGENT_STRATEGY,
        agent=advisor(sample, report("obs", "inc", "urgent"), mode="gemini"),
    )
    stages = audit(run)[0].details["attempts"]
    assert [stage["status"] for stage in stages] == ["accepted", expected, "fallback"]
    assert stages[-1]["provider"] == "base_priorities"
    assert audit(run)[0].details["effective_priorities"] == []
    assert run.incidents == run_simulation(sample, OPTIMIZED_STRATEGY).incidents


@pytest.mark.parametrize(
    ("ids", "status"),
    [
        (["inc"], "accepted"),
        ([], "accepted"),
        (["invented"], "unknown_incident"),
        (["inc", "inc"], "duplicate_incident"),
    ],
)
def test_ollama_compact_reply_selects_only_supported_incidents(
    monkeypatch, ids, status
):
    sample = scenario(incidents=[make_incident(urgency="routine")])
    monkeypatch.setenv("OLLAMA_MODEL", "local-model:test")

    def generate(endpoint, payload, schema):
        assert set(schema["required"]) == {"snapshot_id", "incident_ids"}
        assert len(payload["snapshot_id"]) == 16
        assert payload["allowed_incident_ids"] == ["inc"]
        return ProviderReply(
            json.dumps({"snapshot_id": payload["snapshot_id"], "incident_ids": ids}),
            endpoint.model,
        )

    monkeypatch.setattr(Endpoint, "generate", generate)
    run = run_simulation(
        sample,
        AGENT_STRATEGY,
        agent=advisor(sample, report("obs", "inc", "critical"), mode="ollama"),
    )
    decision = audit(run)[0].details
    assert decision["attempts"][0]["status"] == status
    expected = [
        {
            "incident_id": "inc",
            "urgency": "urgent",
            "evidence_ids": ["obs"],
            "rationale": "fresh-consistent-observations",
        }
    ]
    assert decision["effective_priorities"] == (expected if ids == ["inc"] else [])


def test_hosted_opt_in_grok_to_gemini_and_budget(monkeypatch):
    sample = scenario()
    for key, value in {
        "ALLOW_HOSTED_LLM": "true",
        "ALLOW_GROK": "true",
        "XAI_MODEL": "grok-test",
        "XAI_API_KEY": "synthetic-grok-key",
        "GEMINI_MODEL": "gemini-test",
        "GEMINI_API_KEY": "synthetic-gemini-key",
    }.items():
        monkeypatch.setenv(key, value)
    calls = []

    def generate(endpoint, payload, schema):
        calls.append(endpoint.provider)
        if endpoint.provider == "grok":
            raise ProviderFailure("quota")
        return echoed(payload, "gemini-test-revision")

    monkeypatch.setattr(Endpoint, "generate", generate)
    configured = advisor(
        sample, report("obs", "inc", "critical"), mode="hosted", live_call_limit=3
    )
    result = run_simulation(sample, AGENT_STRATEGY, agent=configured)
    assert calls == ["grok", "gemini", "grok"]
    assert [item["status"] for item in audit(result)[0].details["attempts"]] == [
        "quota",
        "accepted",
        "quota",
        "budget_exhausted",
        "fallback",
    ]
    assert result.incidents == run_simulation(sample, OPTIMIZED_STRATEGY).incidents
    calls.clear()
    monkeypatch.delenv("ALLOW_GROK")
    result = run_simulation(
        sample,
        AGENT_STRATEGY,
        agent=advisor(sample, report("obs", "inc", "critical"), mode="hosted"),
    )
    assert calls == ["gemini", "gemini"]
    assert audit(result)[0].details["attempts"][1]["model"] == "gemini-test"
    calls.clear()
    monkeypatch.delenv("ALLOW_HOSTED_LLM")
    result = run_simulation(
        sample,
        AGENT_STRATEGY,
        agent=advisor(sample, report("obs", "inc", "critical"), mode="hosted"),
    )
    assert calls == []
    assert audit(result)[0].details["attempts"][0]["status"] == "hosted_disabled"


@pytest.mark.parametrize("mode", ["missing_configuration", "invalid_endpoint"])
def test_unconfigured_local_model_uses_rules(monkeypatch, mode):
    sample = scenario()
    monkeypatch.delenv("OLLAMA_MODEL", raising=False)
    monkeypatch.setenv(
        "OLLAMA_BASE_URL",
        "http://192.0.2.1" if mode == "invalid_endpoint" else "http://127.0.0.1:11434",
    )
    result = run_simulation(
        sample,
        AGENT_STRATEGY,
        agent=advisor(sample, report("obs", "inc", "critical"), mode="ollama"),
    )
    assert audit(result)[0].details["attempts"][0]["status"] == mode
    assert audit(result)[0].details["effective_priorities"] == []


@pytest.mark.parametrize("provider", ["grok", "gemini", "ollama"])
def test_http_adapter_formats_structured_request_and_uses_configured_model(
    monkeypatch, provider
):
    def handle(request):
        data = json.loads(request.content)
        if provider == "gemini":
            assert request.headers["x-goog-api-key"] == "sample-key"
            assert data["generationConfig"]["responseMimeType"] == "application/json"
            response = {
                "modelVersion": "gemini-example",
                "candidates": [{"content": {"parts": [{"text": "{}"}]}}],
            }
        elif provider == "grok":
            assert request.headers["authorization"] == "Bearer sample-key"
            assert data["response_format"]["json_schema"]["strict"]
            response = {
                "model": "grok-example",
                "choices": [{"message": {"content": "{}"}}],
            }
        else:
            assert "authorization" not in request.headers
            assert data["stream"] is False and data["format"] == {"type": "object"}
            response = {"model": "ollama-example", "message": {"content": "{}"}}
        return httpx.Response(
            200, stream=httpx.ByteStream(json.dumps(response).encode())
        )

    client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: client(transport=httpx.MockTransport(handle), **kwargs),
    )
    endpoint = Endpoint(
        provider, "example", "http://127.0.0.1:11434/mock", "sample-key"
    )
    assert endpoint.generate(
        {"stage": "incident_intelligence"}, {"type": "object"}
    ) == ProviderReply("{}", "example")


def test_transport_timeout_and_quota_use_bounded_failures(monkeypatch):
    client = httpx.AsyncClient

    def succeed_or_timeout(request):
        if request.url.path == "/timeout":
            raise httpx.ReadTimeout("raw-message", request=request)
        return httpx.Response(429)

    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: client(
            transport=httpx.MockTransport(succeed_or_timeout), **kwargs
        ),
    )
    for status in ("timeout", "quota"):
        with pytest.raises(ProviderFailure, match=f"^{status}$"):
            Endpoint("ollama", "example", f"http://localhost/{status}").generate(
                {"stage": "incident_intelligence"}, {}
            )


def test_observation_sidecar_rejects_unknown_incident_and_duplicate_keys(tmp_path):
    sample = scenario()
    path = tmp_path / "observations.json"
    valid = Observations(
        scenario_id=sample.id, observations=(report("evidence", "inc", "urgent"),)
    ).model_dump_json()
    path.write_text(valid.replace('"inc"', '"missing"'), encoding="utf-8")
    with pytest.raises(ValueError, match="unknown incident"):
        load_observations(sample, path)
    path.write_text(
        valid.replace('"minute":0', '"minute":1,"minute":0'), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="Invalid observations"):
        load_observations(sample, path)


def test_three_strategy_flood_fixture_exports_replay(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("LLM_MODE", raising=False)
    first, replay = tmp_path / "first", tmp_path / "replay"
    for directory in (first, replay):
        assert main(["compare", "--include-agent", "--output-dir", str(directory)]) == 0
    comparison = json.loads((first / "comparison.json").read_bytes())
    assert len(comparison["strategies"]) == 3
    assert comparison["agent"]["accepted_stages_by_provider"] == {"fixture": 6}
    assert comparison["agent"]["fallback_stages"] == 0
    assert comparison["agent"]["ticks_with_priority_changes"] == 3
    assert comparison["agent"]["optimizer"]["rejected_batches"] == 0
    files = [path.relative_to(first) for path in first.rglob("*") if path.is_file()]
    assert len(files) == 14
    assert all(
        (first / path).read_bytes() == (replay / path).read_bytes() for path in files
    )
    manifest = json.loads((first / AGENT_STRATEGY / "manifest.json").read_bytes())
    assert manifest["agent"]["requested_mode"] == "fixture"
    assert len(manifest["agent"]["observations_sha256"]) == 64
    assert main(["run", "--strategy", AGENT_STRATEGY, "--output-dir", str(first)]) == 1
    assert "already exists" in capsys.readouterr().err
