import json
import os
import shutil
import socket
import subprocess
import time
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
import pytest

from disasterops.simulator.browser_runs import BrowserRunRequest, execute_browser_run
from disasterops.simulator.scenarios import BUNDLED_SCENARIOS, load_scenario

playwright = pytest.importorskip("playwright.sync_api")
FRONTEND = Path(__file__).resolve().parents[1] / "frontend"
PREFIX = "/api/v1/sim"


@pytest.fixture
def hosted_workbench(tmp_path):
    manifest = FRONTEND / ".next/server/app-paths-manifest.json"
    if not manifest.is_file() or f"{PREFIX}/[...segments]/route" not in json.loads(
        manifest.read_text(encoding="utf-8")
    ):
        pytest.skip(
            "Build the hosted workbench with npm --prefix frontend run build:hosted"
        )
    node = shutil.which("node")
    assert node, "The hosted workbench requires Node.js"
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    origin = f"http://127.0.0.1:{port}"
    log_path = tmp_path / "next.log"
    with log_path.open("w", encoding="utf-8") as log:
        process = subprocess.Popen(
            [
                node,
                "node_modules/next/dist/bin/next",
                "start",
                "-H",
                "127.0.0.1",
                "-p",
                str(port),
            ],
            cwd=FRONTEND,
            env=os.environ
            | {
                "SIM_HOSTED": "1",
                "NEXT_TELEMETRY_DISABLED": "1",
                "SIM_API_INTERNAL_URL": "",
                "SIM_INTERNAL_TOKEN": "",
            },
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            deadline = time.monotonic() + 15
            with httpx.Client(timeout=1, trust_env=False) as client:
                while process.poll() is None and time.monotonic() < deadline:
                    try:
                        if client.get(origin).status_code == 200:
                            break
                    except httpx.RequestError:
                        pass
                    time.sleep(0.1)
                else:
                    pytest.fail(log_path.read_text(encoding="utf-8"))
            yield origin
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)


def test_hosted_results_recover_from_temporary_storage_failures(hosted_workbench):
    scenario = load_scenario(BUNDLED_SCENARIOS["flood-v1"])
    bundle = execute_browser_run(
        BrowserRunRequest(scenario=scenario, strategies=["nearest-reachable"])
    )
    key = str(uuid4())
    history = {
        "key": key,
        "title": "Saved Flood comparison",
        "created": "2026-01-01T00:00:00+00:00",
        "seed": scenario.seed,
        "status": "completed",
    }
    counts = Counter()

    def respond(route):
        path = urlsplit(route.request.url).path
        counts[(route.request.method, path)] += 1
        attempt = counts[("GET", path)]
        if path == f"{PREFIX}/scenarios":
            route.fulfill(json=[])
        elif path == f"{PREFIX}/comparisons" and attempt > 1:
            route.fulfill(json=[history])
        elif path == f"{PREFIX}/comparisons/{key}" and attempt > 3:
            route.fulfill(json=history | {"bundle": bundle})
        else:
            route.fulfill(
                status=503, json={"detail": "Hosted storage is temporarily unavailable"}
            )

    with playwright.sync_playwright() as driver, driver.chromium.launch() as browser:
        page = browser.new_page()
        page.route(f"{hosted_workbench}{PREFIX}/**", respond)
        page.goto(f"{hosted_workbench}/#results")
        playwright.expect(
            page.get_by_text("Hosted simulator", exact=True)
        ).to_be_visible()
        playwright.expect(
            page.get_by_role("heading", name="Could not load saved comparison")
        ).to_be_visible(timeout=15_000)
        playwright.expect(
            page.get_by_role("button", name="Saved Flood comparison", exact=False)
        ).to_contain_text("Complete")
        assert counts[("GET", f"{PREFIX}/versions")] == 3
        assert counts[("GET", f"{PREFIX}/comparisons")] == 2
        assert counts[("GET", f"{PREFIX}/comparisons/{key}")] == 3
        page.get_by_role("button", name="Retry loading").click()
        playwright.expect(
            page.get_by_role("region", name="Strategy comparison table")
        ).to_be_visible()
        assert counts[("GET", f"{PREFIX}/comparisons/{key}")] == 4
        assert {method for method, _ in counts} == {"GET"}
