import json
from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from disasterops.simulator.__main__ import main
from disasterops.simulator.scenarios import BUNDLED_SCENARIOS, MAX_SCENARIO_BYTES
from server import app

PREFIX = "/api/v1/sim"


def test_default_app_lists_flood_fixture_without_legacy_configuration(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "invalid-for-any-database-connection")
    monkeypatch.setenv("XAI_API_KEY", "unused-synthetic-test-key")
    with TestClient(app) as client:
        assert "DisasterOps AI Simulator" in client.get("/").text
        fixture = client.get(PREFIX + "/scenarios/flood-v1")
        assert fixture.status_code == 200
        summary = client.get(PREFIX + "/scenarios").json()
        validated = client.post(PREFIX + "/scenarios/validate", json=fixture.json())
        assert validated.status_code == 200
        assert summary == [validated.json()]
        assert summary[0]["counts"] == {
            "nodes": 9,
            "edges": 19,
            "incidents": 20,
            "teams": 4,
            "facilities": 3,
            "events": 7,
        }
        schema = client.get(PREFIX + "/schema").json()
        version = schema["properties"]["schema_version"]
        assert version["minimum"] == version["maximum"] == 1
        paths = client.get("/openapi.json").json()["paths"]
        assert PREFIX + "/scenarios/validate" in paths
        assert client.get("/docs").status_code == 404
        assert client.get(PREFIX + "/scenarios/missing-fixture").status_code == 404
        assert client.get("/share-location").status_code == 404
        assert client.get("/api/v1/auth/me").status_code == 404
        assert client.post("/api/v1/sms/gateway/webhook", json={}).status_code == 404


def test_validation_reports_exact_field_locations_for_cross_references():
    with TestClient(app) as client:
        scenario = client.get(PREFIX + "/scenarios/flood-v1").json()
        original = deepcopy(scenario)
        scenario["edges"][0]["to_node"] = "missing"
        scenario["incidents"][1]["id"] = scenario["incidents"][0]["id"]
        scenario["incidents"][0]["arrival_minute"] = 121
        scenario["events"][0]["edge_id"] = "closed-missing-edge"
        scenario["events"][2]["minute"] = 121
        result = client.post(PREFIX + "/scenarios/validate", json=scenario)
        assert result.status_code == 422
        issues = {
            (tuple(issue["loc"]), issue["type"]) for issue in result.json()["detail"]
        }
        assert issues == {
            (("edges", 0, "to_node"), "unknown_reference"),
            (("incidents", 1, "id"), "duplicate_id"),
            (("incidents", 0, "arrival_minute"), "outside_horizon"),
            (("events", 0, "edge_id"), "unknown_reference"),
            (("events", 2, "minute"), "outside_horizon"),
        }
        assert "closed-missing-edge" not in result.text
        assert client.get(PREFIX + "/scenarios/flood-v1").json() == original


def test_http_rejects_unknown_or_malformed_inputs_and_bounds_payload():
    with TestClient(app) as client:
        url = PREFIX + "/scenarios/validate"
        assert client.post(url, content="{}").status_code == 415
        headers = {"Content-Type": "application/json"}
        malformed = client.post(url, content="{broken", headers=headers)
        assert malformed.status_code == 422
        assert malformed.json()["detail"][0]["type"] == "json_invalid"
        large = client.post(
            url, content=b" " * (MAX_SCENARIO_BYTES + 1), headers=headers
        )
        assert large.status_code == 413
        scenario = client.get(PREFIX + "/scenarios/flood-v1").json()
        assert (
            client.post(url, json=scenario | {"schema_version": True}).status_code
            == 422
        )
        assert (
            client.post(url, json=scenario | {"schema_version": 2}).status_code == 422
        )
        scenario["events"][0]["type"] = "unknown-test-event"
        scenario["unexpected-test-field"] = "unused-test-value"
        invalid = client.post(url, json=scenario)
        assert invalid.status_code == 422
        assert ("events", 0, "type") in {
            tuple(item["loc"]) for item in invalid.json()["detail"]
        }
        assert "unknown-test-event" not in invalid.text
        assert "unexpected-test-field" not in invalid.text
        assert "unused-test-value" not in invalid.text


def test_cli_validates_bundled_and_custom_files(tmp_path, capsys):
    assert main(["list"]) == 0
    assert json.loads(capsys.readouterr().out)[0]["id"] == "flood-v1"
    assert main(["validate"]) == 0
    assert json.loads(capsys.readouterr().out)["counts"]["incidents"] == 20
    assert main(["schema"]) == 0
    assert "RoadStatusEvent" in json.loads(capsys.readouterr().out)["$defs"]

    custom = tmp_path / "custom.json"
    scenario = json.loads(BUNDLED_SCENARIOS["flood-v1"].read_text(encoding="utf-8"))
    scenario["id"] = "custom-flood"
    custom.write_text(json.dumps(scenario), encoding="utf-8")
    assert main(["validate", str(custom)]) == 0
    assert json.loads(capsys.readouterr().out)["id"] == "custom-flood"
    scenario["events"][0]["edge_id"] = "missing-edge"
    custom.write_text(json.dumps(scenario), encoding="utf-8")
    assert main(["validate", str(custom)]) == 1
    error = json.loads(capsys.readouterr().err)["detail"][0]
    assert error["loc"] == ["events", 0, "edge_id"]
    assert main(["validate", str(tmp_path / "missing.json")]) == 1
    assert "could not be read" in capsys.readouterr().err
    custom.write_bytes(b" " * (MAX_SCENARIO_BYTES + 1))
    assert main(["validate", str(custom)]) == 1
    assert "256 KiB" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("field", "duplicate", "location"),
    [
        ("seed", '"seed": 424242, ', ["seed"]),
        ("minute", r'"minu\u0074e": 424242, ', ["events", 0, "minute"]),
        ("seed", '"private-label": 424242, "private-label": 424242, ', ["<unknown>"]),
    ],
)
def test_duplicate_json_keys_are_rejected_in_cli_and_http(
    field, duplicate, location, tmp_path, capsys
):
    path = tmp_path / "duplicate.json"
    fixture = BUNDLED_SCENARIOS["flood-v1"].read_text(encoding="utf-8")
    path.write_text(
        fixture.replace(f'"{field}":', f'{duplicate}"{field}":', 1), encoding="utf-8"
    )
    expected = [
        {"loc": location, "type": "duplicate_key", "msg": "Duplicate JSON property"}
    ]
    assert main(["validate", str(path)]) == 1
    cli_error = capsys.readouterr().err
    assert json.loads(cli_error)["detail"] == expected
    target = tmp_path / "output"
    assert main(["run", str(path), "--output-dir", str(target)]) == 1
    assert not target.exists()
    with TestClient(app) as client:
        response = client.post(
            PREFIX + "/scenarios/validate",
            content=path.read_bytes(),
            headers={"Content-Type": "application/json"},
        )
    assert response.status_code == 422
    assert response.json()["detail"] == expected
    for submitted_value in ("private-label", "424242"):
        assert submitted_value not in cli_error
        assert submitted_value not in response.text
