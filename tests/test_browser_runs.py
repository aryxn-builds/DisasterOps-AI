import json

import pytest
from fastapi.testclient import TestClient

from disasterops.simulator.api import create_app
from disasterops.simulator.browser_runs import MAX_RUN_BYTES

PREFIX = "/api/v1/sim"


@pytest.fixture
def local_client():
    with TestClient(
        create_app(), base_url="http://127.0.0.1", client=("127.0.0.1", 50000)
    ) as client:
        yield client


def test_browser_run_matches_flood_exports_and_forces_fixture(
    local_client, monkeypatch
):
    monkeypatch.setenv("LLM_MODE", "hosted")
    monkeypatch.setenv("ALLOW_HOSTED_LLM", "true")
    scenario = local_client.get(PREFIX + "/scenarios/flood-v1").json()
    payload = {
        "scenario": scenario,
        "strategies": ["nearest-reachable", "ortools", "agent-assisted"],
        "use_fixture_observations": True,
    }
    response = local_client.post(PREFIX + "/runs", json=payload)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["scenario"] == scenario
    fixture_evidence = local_client.get(PREFIX + "/scenarios/flood-v1/observations")
    assert fixture_evidence.status_code == 200
    assert result["observations"] == fixture_evidence.json()
    hashes = set()
    for name, run in result["runs"].items():
        assert run["summary"]["served_incidents"] == 15
        assert len(run["incidents"]) == 20
        assert run["manifest"]["strategy"] == name
        assert "first_response_minute" in run["csv"].splitlines()[0]
        hashes.add(run["manifest"]["scenario_sha256"])
    assert len(hashes) == 1
    agent_run = result["runs"]["agent-assisted"]
    assert agent_run["manifest"]["agent"]["requested_mode"] == "fixture"
    assert agent_run["manifest"]["agent"]["live_calls_attempted"] == 0
    assert agent_run["summary"]["median_response_minutes"] == 13
    assert local_client.post(PREFIX + "/runs", json=payload).content == response.content


def test_browser_run_rejects_remote_origins_size_and_invalid_input(local_client):
    url = PREFIX + "/runs"
    assert (
        local_client.post(
            url, json={}, headers={"Origin": "https://example.test"}
        ).status_code
        == 403
    )
    assert (
        local_client.post(url, json={}, headers={"Host": "example.test"}).status_code
        == 403
    )
    assert local_client.post(url, content="{}").status_code == 415
    headers = {"Content-Type": "application/json"}
    assert (
        local_client.post(
            url, content=b" " * (MAX_RUN_BYTES + 1), headers=headers
        ).status_code
        == 413
    )
    result = local_client.post(
        url, content='{"strategies": [], "strategies": []}', headers=headers
    )
    assert result.status_code == 422
    assert result.json()["detail"][0]["type"] == "duplicate_key"
    scenario = local_client.get(PREFIX + "/scenarios/flood-v1").json()
    assert (
        local_client.post(
            url, json={"scenario": scenario, "strategies": ["ortools", "ortools"]}
        ).status_code
        == 422
    )
    scenario["horizon_minutes"] = 2
    result = local_client.post(
        url, json={"scenario": scenario, "strategies": ["ortools"]}
    )
    assert result.status_code == 422
    assert any(
        issue["loc"][:2] == ["scenario", "incidents"]
        for issue in result.json()["detail"]
    )


def test_browser_run_observations_and_deadline_are_checked(local_client, monkeypatch):
    url = PREFIX + "/runs"
    scenario = local_client.get(PREFIX + "/scenarios/flood-v1").json()
    payload = {"scenario": scenario, "strategies": ["agent-assisted"]}
    invalid = '{"scenario_id":"flood-v1","scenario_id":"flood-v1"}'
    response = local_client.post(url, json=payload | {"observations_json": invalid})
    assert response.status_code == 422
    assert response.json()["detail"][0]["type"] == "duplicate_key"
    valid = json.dumps({"scenario_id": "flood-v1", "observations": []})
    assert (
        local_client.post(url, json=payload | {"observations_json": valid}).status_code
        == 200
    )
    monkeypatch.setattr("disasterops.simulator.browser_runs.BROWSER_RUN_SECONDS", 0)
    assert local_client.post(url, json=payload).status_code == 504
