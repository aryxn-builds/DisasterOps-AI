import asyncio
import gzip
import json
from concurrent.futures import ThreadPoolExecutor
from threading import Lock

import httpx
import pytest
from test_agents import audit, echoed, report
from test_simulation_engine import scenario

from disasterops.simulator.agent_providers import (
    LIVE_CALL_LIMIT,
    RESPONSE_LIMIT,
    Endpoint,
    ProviderFailure,
)
from disasterops.simulator.agents import (
    FLOOD_OBSERVATIONS,
    AgentAdvisor,
    Observations,
    load_observations,
)
from disasterops.simulator.engine import (
    AGENT_STRATEGY,
    OPTIMIZED_STRATEGY,
    run_simulation,
)
from disasterops.simulator.exports import export_run
from disasterops.simulator.scenarios import BUNDLED_SCENARIOS, load_scenario


def mock_transport(monkeypatch, handler):
    client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **settings: client(transport=httpx.MockTransport(handler), **settings),
    )


def hosted_settings(monkeypatch):
    for name, value in {
        "ALLOW_HOSTED_LLM": "true",
        "ALLOW_GROK": "true",
        "XAI_API_KEY": "synthetic-grok-key",
        "GEMINI_API_KEY": "synthetic-gemini-key",
        "XAI_MODEL": "grok-configured",
        "GEMINI_MODEL": "gemini-configured",
    }.items():
        monkeypatch.setenv(name, value)


@pytest.mark.parametrize(
    ("observations", "scenario_id", "message"),
    [
        (
            (report("obs", "incident-03", "critical", 5),) * 2,
            "flood-v1",
            "duplicate ID",
        ),
        (
            (report("obs", "missing-incident", "critical", 6),),
            "flood-v1",
            "unknown incident",
        ),
        ((report("obs", "incident-03", "critical", 4),), "flood-v1", "scenario window"),
        (
            (report("obs", "incident-03", "critical", 121),),
            "flood-v1",
            "scenario window",
        ),
        (
            (report("obs", "incident-03", "critical", 5),),
            "another-scenario",
            "scenario ID",
        ),
    ],
)
def test_direct_advisor_cannot_plan_with_invalid_observations(
    monkeypatch, observations, scenario_id, message
):
    sample = load_scenario(BUNDLED_SCENARIOS["flood-v1"])
    advisor = AgentAdvisor(
        Observations(scenario_id=scenario_id, observations=observations), "fixture"
    )

    def should_not_plan(*args, **kwargs):
        pytest.fail("Invalid evidence reached planning")

    monkeypatch.setattr("disasterops.simulator.optimizer.solve_batch", should_not_plan)
    with pytest.raises(ValueError, match=message):
        run_simulation(sample, AGENT_STRATEGY, agent=advisor)


@pytest.mark.parametrize(
    "key", ["synthetic-é-key", "synthetic\nkey", " synthetic-key", "synthetic\tkey"]
)
def test_malformed_credentials_are_skipped_before_transport(monkeypatch, key):
    hosted_settings(monkeypatch)
    monkeypatch.setenv("XAI_API_KEY", key)
    monkeypatch.delenv("GEMINI_API_KEY")

    def forbidden(request):
        pytest.fail("Malformed credentials reached HTTP transport")

    mock_transport(monkeypatch, forbidden)
    sample = scenario()
    observations = Observations(
        scenario_id=sample.id, observations=(report("obs", "inc", "critical"),)
    )
    result = run_simulation(
        sample, AGENT_STRATEGY, agent=AgentAdvisor(observations, "hosted")
    )
    decision = audit(result)[0].details
    assert [attempt["status"] for attempt in decision["attempts"][:3]] == [
        "invalid_credentials",
        "missing_configuration",
        "fallback",
    ]
    assert decision["live_calls_attempted"] == 0
    assert result.incidents == run_simulation(sample, OPTIMIZED_STRATEGY).incidents
    endpoint = Endpoint("grok", "grok-configured", "https://example.invalid", key)
    with pytest.raises(ProviderFailure, match="^invalid_credentials$"):
        endpoint.generate({"stage": "incident_intelligence"}, {})


@pytest.mark.parametrize(
    ("error", "status"),
    [
        (httpx.InvalidURL, "invalid_endpoint"),
        (httpx.LocalProtocolError, "invalid_request"),
        (RuntimeError, None),
    ],
)
def test_expected_http_configuration_errors_are_sanitized(monkeypatch, error, status):
    def raise_error(request):
        raise error("synthetic-sensitive-message")

    mock_transport(monkeypatch, raise_error)
    endpoint = Endpoint("ollama", "local-configured", "http://127.0.0.1:11434/api/chat")
    with pytest.raises(ProviderFailure if status else RuntimeError) as captured:
        endpoint.generate({"stage": "incident_intelligence"}, {})
    if status:
        assert str(captured.value) == status
    else:
        assert str(captured.value) == "synthetic-sensitive-message"


def test_provider_model_substrings_and_cross_provider_configuration_stay_out_of_exports(
    monkeypatch, tmp_path
):
    hosted_settings(monkeypatch)
    grok = "synthetic-grok-key"
    gemini = "synthetic-gemini-key"
    monkeypatch.setenv("GEMINI_MODEL", f"misconfigured-{grok}-suffix")

    def respond(request):
        assert request.url.host == "api.x.ai"
        assert request.headers["authorization"] == f"Bearer {grok}"
        payload = json.loads(json.loads(request.content)["messages"][1]["content"])
        payload = {
            "model": f"revision-{grok}-{gemini}",
            "provider_private_field": "raw-provider-response-sentinel",
            "choices": [{"message": {"content": echoed(payload).content}}],
        }
        return httpx.Response(
            200, stream=httpx.ByteStream(json.dumps(payload).encode())
        )

    mock_transport(monkeypatch, respond)
    sample = scenario()
    advisor = AgentAdvisor(
        Observations(
            scenario_id=sample.id, observations=(report("obs", "inc", "critical"),)
        ),
        "hosted",
    )
    run = run_simulation(sample, AGENT_STRATEGY, agent=advisor)
    assert {item["model"] for item in audit(run)[0].details["attempts"]} == {
        "grok-configured"
    }
    destination = tmp_path / "safe"
    export_run(destination, sample, run, AGENT_STRATEGY, agent=advisor)
    manifest = json.loads((destination / "manifest.json").read_bytes())
    assert manifest["agent"]["configured_models"] == {
        "grok": "grok-configured",
        "gemini": None,
    }
    assert manifest["agent"]["live_calls_attempted"] == 2
    for secret in (
        grok,
        gemini,
        "raw-provider-response-sentinel",
        "Choose an empty list",
        "Authorization",
    ):
        assert all(
            secret.encode() not in file.read_bytes() for file in destination.iterdir()
        )
    assert grok not in repr(advisor) and gemini not in repr(advisor)


def test_reused_advisor_allocates_independent_budgets_for_sequential_and_parallel_runs(
    monkeypatch, tmp_path
):
    hosted_settings(monkeypatch)
    calls = []
    lock = Lock()

    def respond(endpoint, payload, schema):
        with lock:
            calls.append(endpoint.provider)
        if endpoint.provider == "grok":
            raise ProviderFailure("quota")
        return echoed(payload, "untrusted-model-revision")

    monkeypatch.setattr(Endpoint, "generate", respond)
    sample = load_scenario(BUNDLED_SCENARIOS["flood-v1"])
    advisor = AgentAdvisor(load_observations(sample, FLOOD_OBSERVATIONS), "hosted")
    first = run_simulation(sample, AGENT_STRATEGY, agent=advisor)
    with ThreadPoolExecutor(max_workers=2) as pool:
        other = [
            pool.submit(run_simulation, sample, AGENT_STRATEGY, agent=advisor)
            for _ in range(2)
        ]
        assert all(future.result() == first for future in other)
    assert len(calls) == LIVE_CALL_LIMIT * 3
    attempts = [item.details for item in audit(first)]
    assert sum(item["live_calls_attempted"] for item in attempts) == LIVE_CALL_LIMIT
    assert attempts[-1]["live_calls_remaining"] == 0
    assert any(
        stage["status"] == "budget_exhausted"
        for item in attempts
        for stage in item["attempts"]
    )
    destination = tmp_path / "run"
    export_run(destination, sample, first, AGENT_STRATEGY, agent=advisor)
    manifest = json.loads((destination / "manifest.json").read_bytes())
    assert (
        manifest["agent"]["live_call_limit"]
        == manifest["agent"]["live_calls_attempted"]
        == LIVE_CALL_LIMIT
    )


def test_intelligence_response_cannot_be_reused_for_coordinator(monkeypatch):
    monkeypatch.setenv("OLLAMA_MODEL", "audit-local")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    replies = []

    def repeat(endpoint, payload, schema):
        if not replies:
            replies.append(echoed(payload))
        return replies[0]

    monkeypatch.setattr(Endpoint, "generate", repeat)
    sample = scenario()
    advisor = AgentAdvisor(
        Observations(
            scenario_id=sample.id, observations=(report("obs", "inc", "critical"),)
        ),
        "ollama",
    )
    run = run_simulation(sample, AGENT_STRATEGY, agent=advisor)
    assert [item["status"] for item in audit(run)[0].details["attempts"]] == [
        "accepted",
        "stale_snapshot",
        "fallback",
    ]
    assert run.incidents == run_simulation(sample, OPTIMIZED_STRATEGY).incidents


def test_rules_use_same_flood_observations_as_fixture_without_transport(
    monkeypatch, tmp_path
):
    sample = load_scenario(BUNDLED_SCENARIOS["flood-v1"])

    def forbidden(request):
        pytest.fail("An offline cohort contacted HTTP transport")

    mock_transport(monkeypatch, forbidden)
    evidence = load_observations(sample, FLOOD_OBSERVATIONS)
    fixture = run_simulation(
        sample, AGENT_STRATEGY, agent=AgentAdvisor(evidence, "fixture")
    )
    rules_advisor = AgentAdvisor(evidence, "rules")
    rules = run_simulation(sample, AGENT_STRATEGY, agent=rules_advisor)
    assert rules.summary == fixture.summary and rules.incidents == fixture.incidents
    assert [event.details["effective_priorities"] for event in audit(rules)] == [
        event.details["effective_priorities"] for event in audit(fixture)
    ]
    for event in audit(rules):
        assert event.details["live_calls_attempted"] == 0
        assert {attempt["provider"] for attempt in event.details["attempts"]} == {
            "rules"
        }
    export_run(tmp_path / "rules", sample, rules, AGENT_STRATEGY, agent=rules_advisor)
    assert (
        json.loads((tmp_path / "rules" / "manifest.json").read_bytes())["agent"][
            "requested_mode"
        ]
        == "rules"
    )


class ChunkedBody(httpx.AsyncByteStream):
    def __init__(self, body):
        self.body = body

    async def __aiter__(self):
        for start in range(0, len(self.body), 11):
            yield self.body[start : start + 11]


@pytest.mark.parametrize(
    ("encoding", "body", "status"),
    [
        ("identity", b'{"message":{"content":"{}"}}', None),
        ("GZip", gzip.compress(b'{"message":{"content":"{}"}}'), None),
        (
            "gzip",
            gzip.compress(b'{"message":{"content":"{}"}}')[:-4],
            "invalid_compression",
        ),
        ("gzip", b"invalid-gzip-data", "invalid_compression"),
        ("gzip", gzip.compress(b" " * (RESPONSE_LIMIT + 1)), "response_too_large"),
        ("identity", b" " * (RESPONSE_LIMIT + 1), "response_too_large"),
        ("br", b"unused", "unsupported_encoding"),
        ("gzip, identity", b"unused", "unsupported_encoding"),
        (
            "identity",
            b'{"message":{"content":"{}","content":"{}"}}',
            "invalid_response",
        ),
    ],
    ids=[
        "identity",
        "gzip",
        "truncated",
        "malformed",
        "decoded-cap",
        "wire-cap",
        "unsupported",
        "stacked",
        "duplicate-key",
    ],
)
def test_provider_response_encoding_and_both_size_limits(
    monkeypatch, encoding, body, status
):
    def respond(request):
        assert request.headers["accept-encoding"] == "gzip, identity"
        return httpx.Response(
            200, headers={"Content-Encoding": encoding}, stream=ChunkedBody(body)
        )

    mock_transport(monkeypatch, respond)
    endpoint = Endpoint("ollama", "local-configured", "http://127.0.0.1:11434/api/chat")
    if status is None:
        assert endpoint.generate({"stage": "incident_intelligence"}, {}).content == "{}"
    else:
        with pytest.raises(ProviderFailure, match=f"^{status}$"):
            endpoint.generate({"stage": "incident_intelligence"}, {})


def test_streaming_keeps_the_whole_request_deadline(monkeypatch):
    class DelayedBody(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b"{"
            await asyncio.sleep(1)

    monkeypatch.setattr(
        "disasterops.simulator.agent_providers.REQUEST_TIMEOUT_SECONDS", 0.03
    )
    mock_transport(
        monkeypatch, lambda request: httpx.Response(200, stream=DelayedBody())
    )
    endpoint = Endpoint("ollama", "local-configured", "http://127.0.0.1:11434/api/chat")
    with pytest.raises(ProviderFailure, match="^timeout$"):
        endpoint.generate({"stage": "incident_intelligence"}, {})


@pytest.mark.parametrize(
    ("base", "target"),
    [
        ("http://localhost:11434/", "http://127.0.0.1:11434/api/chat"),
        ("http://[::1]:11434", "http://[::1]:11434/api/chat"),
        ("http://localhost:0", ""),
        ("http://localhost:", ""),
        ("http://localhost/api/chat", ""),
        ("http://localhost?debug=1", ""),
        ("http://user@localhost:11434", ""),
        ("http://local\thost:11434", ""),
    ],
)
def test_ollama_configuration_only_resolves_literal_loopback(monkeypatch, base, target):
    monkeypatch.setenv("OLLAMA_BASE_URL", base)
    monkeypatch.setenv("OLLAMA_MODEL", "audit-local")
    sample = scenario()
    endpoint = AgentAdvisor(Observations(scenario_id=sample.id), "ollama").endpoints[0]
    assert endpoint.url == target
    assert endpoint.configuration_issue == (None if target else "invalid_endpoint")
