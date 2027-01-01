import csv
import importlib
import io
import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from secrets import token_urlsafe
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, insert, text, update
from sqlalchemy.engine import make_url

from disasterops.hosting import api
from disasterops.hosting.database import neon_engine
from disasterops.hosting.schema_v1 import comparisons, gate, metadata
from disasterops.hosting.storage import HostedStore
from disasterops.simulator.agent_providers import Endpoint
from disasterops.simulator.scenarios import BUNDLED_SCENARIOS, load_scenario

PREFIX = "/api/v1/sim"


def test_vercel_routes_only_to_frontend_with_a_private_api_binding():
    config_file = Path(__file__).resolve().parents[1] / "vercel.json"
    config = json.loads(config_file.read_text(encoding="utf-8"))
    assert config["rewrites"] == [
        {"source": "/(.*)", "destination": {"service": "frontend"}}
    ]
    assert config["services"]["frontend"]["bindings"] == [
        {
            "type": "service",
            "service": "app",
            "format": "url",
            "env": "SIM_API_INTERNAL_URL",
        }
    ]
    assert config["services"]["app"]["entrypoint"] == "app:app"
    assert "functions" not in config


@pytest.fixture
def database(tmp_path):
    postgres = os.environ.get("SIM_TEST_POSTGRES_URL")
    if postgres:
        url = make_url(postgres)
        assert url.host == "127.0.0.1", "Use a disposable loopback PostgreSQL server"
        name = f"simulator_test_{uuid4().hex}"
        admin = create_engine(url, isolation_level="AUTOCOMMIT")
        with admin.connect() as connection:
            connection.execute(text(f"CREATE DATABASE {name}"))
        admin.dispose()
        engine = create_engine(url.set(database=name))
        config = Config("alembic-hosted.ini")
        with engine.connect() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
            command.upgrade(config, "head")
    else:
        engine = create_engine(f"sqlite:///{tmp_path / 'hosted.db'}").execution_options(
            schema_translate_map={"simulator": None}
        )
        metadata.create_all(engine)
        with engine.begin() as connection:
            connection.execute(insert(gate).values(id=1))
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def hosted(database):
    token = token_urlsafe(32)
    store = HostedStore(database)
    app = api.create_hosted_app(store, token)
    with TestClient(app, base_url="https://private-api.example") as client:
        yield client, store, {"Authorization": f"Bearer {token}"}


def flood():
    return load_scenario(BUNDLED_SCENARIOS["flood-v1"]).model_dump(mode="json")


def save(client, headers, scenario):
    response = client.post(
        PREFIX + "/scenarios",
        headers=headers,
        json={"scenario": scenario, "source": "variant"},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_direct_api_access_requires_proxy_credential(hosted):
    client, _, authorized = hosted
    for method, path in (
        ("GET", "/"),
        ("GET", PREFIX + "/schema"),
        ("GET", PREFIX + "/scenarios/flood-v1"),
        ("GET", PREFIX + "/comparisons"),
        ("POST", PREFIX + "/scenarios/validate"),
        ("POST", PREFIX + "/scenarios"),
        ("POST", PREFIX + "/runs"),
        ("GET", PREFIX + f"/comparisons/{uuid4()}/exports/csv"),
    ):
        assert client.request(method, path).status_code == 403
    assert client.get("/healthz").json() == {"status": "ok"}
    response = client.get(
        PREFIX + "/scenarios", headers={"Authorization": f"Bearer {token_urlsafe(32)}"}
    )
    assert response.status_code == 403
    response = client.get(PREFIX + "/scenarios", headers=authorized)
    assert (
        response.status_code == 200
        and response.headers["cache-control"] == "private, no-store"
    )
    assert client.get("/openapi.json", headers=authorized).status_code == 404


def test_vercel_entry_point_keeps_catalogue_behind_server_credential(monkeypatch):
    token = token_urlsafe(32)
    database_password = token_urlsafe(24)
    monkeypatch.setenv("SIM_INTERNAL_TOKEN", token)
    monkeypatch.setenv(
        "DATABASE_URL",
        f"postgresql://test_role:{database_password}@ep-example-pooler.us-east-1.aws.neon.tech/test_db",
    )
    entry_point = importlib.import_module("app")
    with TestClient(entry_point.app) as client:
        assert client.get(PREFIX + "/scenarios").status_code == 403
        response = client.get(
            PREFIX + "/scenarios", headers={"Authorization": f"Bearer {token}"}
        )
        assert response.status_code == 200
        assert response.json()[0]["id"] == "flood-v1"


def test_hosted_versions_comparison_idempotency_exports_and_fixture_mode(
    hosted, monkeypatch
):
    client, store, authorized = hosted
    monkeypatch.setenv("LLM_MODE", "hosted")

    def no_model(*_args):
        pytest.fail("Hosted fixture workflow attempted a model-provider call")

    monkeypatch.setattr(Endpoint, "generate", no_model)
    first = save(client, authorized, flood())
    assert save(client, authorized, flood())["key"] == first["key"]
    second = save(client, authorized, flood() | {"title": "Flood updated"})
    assert (first["revision"], second["revision"]) == (1, 2)
    assert store.version(first["key"])["scenario"]["title"] != "Flood updated"
    headers = authorized | {"Idempotency-Key": str(uuid4())}
    request = {
        "scenario": flood(),
        "strategies": ["nearest-reachable", "ortools", "agent-assisted"],
        "use_fixture_observations": True,
    }
    response = client.post(PREFIX + "/runs", headers=headers, json=request)
    assert response.status_code == 200, response.text
    bundle = response.json()
    identifier = bundle["comparison_id"]
    assert (
        bundle["runs"]["agent-assisted"]["manifest"]["agent"]["requested_mode"]
        == "fixture"
    )
    assert client.post(PREFIX + "/runs", headers=headers, json=request).json() == bundle
    changed = request | {"scenario": flood() | {"seed": 51}}
    assert (
        client.post(PREFIX + "/runs", headers=headers, json=changed).status_code == 409
    )
    with TestClient(
        api.create_hosted_app(store, authorized["Authorization"].split()[1])
    ) as restarted:
        detail = restarted.get(
            PREFIX + f"/comparisons/{identifier}", headers=authorized
        )
        assert detail.json()["bundle"] == bundle
        assert (
            restarted.get(PREFIX + "/comparisons", headers=authorized).json()[0][
                "status"
            ]
            == "completed"
        )
        exported = restarted.get(
            PREFIX + f"/comparisons/{identifier}/exports/json", headers=authorized
        )
        assert exported.json() == bundle
        response = restarted.get(
            PREFIX + f"/comparisons/{identifier}/exports/csv", headers=authorized
        )
        assert len(list(csv.DictReader(io.StringIO(response.text)))) == 60


def test_comparison_claim_conflicts_and_interrupted_recovery(
    hosted, database, monkeypatch
):
    client, store, authorized = hosted
    version = save(client, authorized, flood())
    first_key = str(uuid4())
    started, release = threading.Event(), threading.Event()
    original = api.execute_browser_run

    def waiting(request):
        started.set()
        assert release.wait(timeout=10)
        return original(request)

    monkeypatch.setattr(api, "execute_browser_run", waiting)
    request = {"version_id": version["key"], "strategies": ["nearest-reachable"]}
    headers = authorized | {"Idempotency-Key": first_key}
    route = PREFIX + "/comparisons"
    with ThreadPoolExecutor() as workers:
        first = workers.submit(client.post, route, headers=headers, json=request)
        try:
            assert started.wait(timeout=5)
            repeat = client.post(route, headers=headers, json=request)
            assert repeat.status_code == 202 and repeat.json()["status"] == "running"
            busy = client.post(
                route,
                headers=authorized | {"Idempotency-Key": str(uuid4())},
                json=request,
            )
            assert busy.status_code == 429
        finally:
            release.set()
        assert first.result().json()["status"] == "completed"

    aborted, _ = store.claim(version["key"], 42, ["nearest-reachable"], str(uuid4()))
    with database.begin() as connection:
        connection.execute(
            update(comparisons)
            .where(comparisons.c.id == aborted)
            .values(started=datetime.now(UTC) - timedelta(minutes=2))
        )
    assert (
        client.get(PREFIX + f"/comparisons/{aborted}", headers=authorized).json()[
            "error"
        ]
        == "interrupted"
    )
    assert (
        client.post(
            route, headers=authorized | {"Idempotency-Key": str(uuid4())}, json=request
        ).json()["status"]
        == "completed"
    )


def test_neon_requires_distinct_pooled_runtime_and_direct_migration_hosts():
    auth = f"postgresql://simulator:{token_urlsafe(16)}@"
    pooled = auth + "ep-example-pooler.us-east-1.aws.neon.tech/demo?sslmode=disable"
    direct = auth + "ep-example.us-east-1.aws.neon.tech/demo"
    assert neon_engine(pooled).url.query == {}
    assert (
        neon_engine(direct, migration=True).url.host
        == "ep-example.us-east-1.aws.neon.tech"
    )
    with pytest.raises(ValueError, match="pooled runtime"):
        neon_engine(direct)
    with pytest.raises(ValueError, match="direct migration"):
        neon_engine(pooled, migration=True)
