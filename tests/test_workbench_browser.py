import json
import socket
import threading
import time

import pytest
import uvicorn

from disasterops.simulator.api import create_app
from disasterops.simulator.scenarios import BUNDLED_SCENARIOS
from disasterops.simulator.workbench_assets import WORKBENCH

playwright = pytest.importorskip("playwright.sync_api")


@pytest.fixture(scope="module")
def workbench():
    if not (WORKBENCH / "index.html").is_file():
        pytest.skip("Build the browser workbench with npm --prefix frontend run build")
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        server = uvicorn.Server(
            uvicorn.Config(create_app(), log_level="error", access_log=False)
        )
        thread = threading.Thread(
            target=server.run, kwargs={"sockets": [listener]}, daemon=True
        )
        thread.start()
        try:
            deadline = time.monotonic() + 5
            while (
                not server.started and time.monotonic() < deadline and thread.is_alive()
            ):
                time.sleep(0.025)
            assert server.started, "Local test server failed to start"
            yield f"http://127.0.0.1:{port}"
        finally:
            server.should_exit = True
            thread.join(timeout=5)


@pytest.fixture(scope="module")
def chromium(workbench):
    with playwright.sync_playwright() as driver, driver.chromium.launch() as browser:
        yield browser


def test_scenarios_run_replay_results_and_export_survive_reload(workbench, chromium):
    with chromium.new_context(viewport={"width": 1280, "height": 900}) as context:
        page = context.new_page()
        errors = []
        external = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on(
            "console",
            lambda message: (
                errors.append(message.text) if message.type == "error" else None
            ),
        )
        page.on(
            "request",
            lambda request: (
                external.append(request.url)
                if not request.url.startswith(workbench)
                else None
            ),
        )
        page.goto(workbench)
        playwright.expect(
            page.get_by_role("heading", name="Scenarios", exact=True)
        ).to_be_visible()
        playwright.expect(
            page.get_by_text("Local simulator", exact=True)
        ).to_be_visible()
        page.get_by_role("link", name="Open run").click()
        page.get_by_role("button", name="Compare strategies").click()
        playwright.expect(
            page.get_by_role("heading", name="Simulation replay")
        ).to_be_visible()
        page.get_by_label("Replay strategy").select_option("agent-assisted")
        page.get_by_label("Inspect incident").select_option("incident-03")
        scrubber = page.get_by_role("slider", name="Simulation minute")
        scrubber.fill("20")
        playwright.expect(page.get_by_text("Closed roads ·")).to_be_visible()
        scrubber.focus()
        scrubber.press("End")
        playwright.expect(page.get_by_text("120 / 120 min")).to_be_visible()
        page.get_by_role("button", name="View results").click()
        result = page.get_by_role("region", name="Strategy comparison table")
        playwright.expect(
            result.get_by_role("row", name="Agent-assisted 29 / 37 5 13 min 28 min 0")
        ).to_be_visible()
        page.get_by_label("Filter trace").select_option("agent")
        trace = page.get_by_role("region", name="Decision events")
        trace.locator("summary").filter(has_text="1 priority changes").first.click()
        playwright.expect(
            trace.get_by_text("Evidence obs-01", exact=False)
        ).to_be_visible()
        with page.expect_download() as exported:
            page.get_by_role("button", name="Results CSV", exact=True).click()
        assert (
            "first_response_minute" in exported.value.path().read_text().splitlines()[0]
        )
        page.set_viewport_size({"width": 320, "height": 900})
        playwright.expect(result).to_be_visible()
        assert result.evaluate("table => table.scrollWidth > table.clientWidth")
        chart = page.get_by_role(
            "img", name="Percentage of eligible demand", exact=False
        )
        assert chart.evaluate("""canvas => {
            canvas.style.width = '900px';
            return canvas.getBoundingClientRect().width <= canvas.parentElement.clientWidth;
        }""")
        assert page.evaluate(
            "document.documentElement.scrollWidth <= window.innerWidth"
        )
        page.reload()
        playwright.expect(
            page.get_by_role("heading", name="Strategy comparison")
        ).to_be_visible()
        page.get_by_label("Result strategy").select_option("ortools")
        run_requests = []
        page.on(
            "request",
            lambda request: (
                run_requests.append(request.url)
                if request.url.endswith("/api/v1/sim/runs")
                else None
            ),
        )
        page.get_by_role("button", name="Replay run", exact=True).click()
        playwright.expect(
            page.get_by_role("heading", name="Simulation replay")
        ).to_be_visible()
        playwright.expect(page.get_by_label("Replay strategy")).to_have_value("ortools")
        page.get_by_role("slider", name="Simulation minute").fill("20")
        playwright.expect(page.get_by_text("Closed roads ·")).to_be_visible()
        assert not run_requests
        assert not errors, errors
        assert not external, external


def test_variant_requires_confirmation_before_saving_incompatible_evidence(
    workbench, chromium
):
    with chromium.new_context() as context:
        page = context.new_page()
        page.goto(workbench)
        page.get_by_role("button", name="Clone and edit").click()
        page.get_by_label("Variant name").fill("Later arrival variant")
        editor = page.get_by_role("group", name="Incident conditions")
        editor.locator("select").first.select_option(label="Incident 03")
        page.get_by_label("Arrival minute").fill("6")
        page.get_by_role("button", name="Validate and save version").click()
        alert = page.get_by_role("alert").filter(has_text="observations fall outside")
        playwright.expect(alert.get_by_text("obs-01", exact=False)).to_be_visible()
        playwright.expect(
            page.get_by_text("New scenario version saved.")
        ).to_have_count(0)
        page.get_by_role(
            "button", name="Save without incompatible observations"
        ).click()
        playwright.expect(
            page.get_by_text("New scenario version saved.")
        ).to_be_visible()
        page.get_by_role("link", name="Open run").click()
        with page.expect_response(
            lambda reply: reply.url.endswith("/runs")
        ) as simulated:
            page.get_by_role("button", name="Compare strategies").click()
        assert simulated.value.status == 200
        sidecar = simulated.value.json()["observations"]
        assert {item["id"] for item in sidecar["observations"]} == {
            "obs-02",
            "obs-03",
            "obs-04",
            "obs-05",
            "obs-06",
        }


def test_team_availability_events_can_be_edited_and_saved_without_add(
    workbench, chromium
):
    with chromium.new_context() as context:
        page = context.new_page()
        page.goto(workbench)
        page.get_by_role("button", name="Clone and edit").click()
        page.get_by_label("Variant name").fill("Team event variant")
        page.get_by_role("button", name="Edit event yard-team-paused").click()
        page.get_by_label("Event minute").fill("38")
        page.get_by_role("button", name="Update timed event").click()
        page.get_by_label("Event type").select_option("team_availability")
        page.get_by_label("Event minute").fill("79")
        page.get_by_label("Available after event").check()
        with page.expect_response(
            lambda reply: reply.url.endswith("/scenarios/validate")
        ) as saved:
            page.get_by_role("button", name="Validate and save version").click()
        assert saved.value.status == 200
        events = saved.value.request.post_data_json["events"]
        edited = next(item for item in events if item["id"] == "yard-team-paused")
        assert edited["minute"] == 38
        added = next(item for item in events if item["minute"] == 79)
        assert added["type"] == "team_availability" and added["available"] is True
        page.get_by_role("link", name="Open run").click()
        with page.expect_response(
            lambda reply: reply.url.endswith("/runs")
        ) as simulated:
            page.get_by_role("button", name="Compare strategies").click()
        assert simulated.value.status == 200
        trace = simulated.value.json()["runs"]["ortools"]["timeline"]
        assert any(
            item["type"] == "scenario_event" and item["details"]["event"] == added
            for item in trace
        )


def test_import_errors_variant_edits_and_failed_runs(workbench, chromium):
    with chromium.new_context() as context:
        page = context.new_page()
        page.goto(workbench)
        playable = json.loads(BUNDLED_SCENARIOS["flood-v1"].read_bytes())
        valid = {**playable, "id": "imported-test", "title": "Imported test case"}
        invalid = json.loads(json.dumps(valid))
        invalid["edges"][0]["to_node"] = "unknown-destination"
        for document in (invalid, valid):
            page.locator("input[type=file]").set_input_files(
                {
                    "name": "scenario.json",
                    "mimeType": "application/json",
                    "buffer": json.dumps(document).encode(),
                }
            )
            if document is invalid:
                playwright.expect(page.get_by_text("edges.0.to_node")).to_be_visible()
        playwright.expect(
            page.get_by_role("heading", name="Imported test case")
        ).to_be_visible()
        page.get_by_role("button", name="Clone and edit").click()
        page.get_by_label("Variant name").fill("Road and capacity variant")
        page.get_by_label("Demand", exact=True).fill("3")
        page.get_by_label("Event minute").fill("17")
        page.get_by_role("button", name="Add timed event").click()
        page.get_by_label("Event type").select_option("facility_capacity")
        page.get_by_label("Event minute").fill("23")
        page.get_by_role("button", name="Add timed event").click()
        page.get_by_role("button", name="Edit event bridge-outbound-closed").click()
        page.get_by_label("Event minute").fill("")
        playwright.expect(
            page.get_by_role("button", name="Validate and save version")
        ).to_be_disabled()
        page.get_by_label("Event minute").fill("19")
        with page.expect_response(
            lambda reply: reply.url.endswith("/scenarios/validate")
        ) as validation:
            page.get_by_role("button", name="Validate and save version").click()
        assert validation.value.ok
        saved = validation.value.request.post_data_json
        assert (
            next(
                event["minute"]
                for event in saved["events"]
                if event["id"] == "bridge-outbound-closed"
            )
            == 19
        )
        playwright.expect(
            page.get_by_text("New scenario version saved.")
        ).to_be_visible()
        page.get_by_role("link", name="Open run").click()
        page.get_by_label("Horizon (min)").fill("2")
        page.get_by_role("button", name="Compare strategies").click()
        playwright.expect(page.get_by_text("Check these fields")).to_be_visible()
        page.get_by_role("navigation", name="Workbench").get_by_role(
            "link", name="Results"
        ).click()
        playwright.expect(
            page.get_by_role("heading", name="Simulation failed")
        ).to_be_visible()
        page.get_by_role("link", name="Back to Run").click()
        page.get_by_label("Horizon (min)").fill("120")
        page.get_by_label("OR-Tools").uncheck()
        page.get_by_label("Agent-assisted").uncheck()
        page.get_by_role("button", name="Run simulation").click()
        playwright.expect(
            page.get_by_role("heading", name="Simulation replay")
        ).to_be_visible()
        page.get_by_role("slider", name="Simulation minute").fill("23")
        playwright.expect(page.get_by_text("capacity changes to 0")).to_be_visible()


@pytest.mark.parametrize("width", [320, 768])
def test_workbench_keyboard_and_responsive_layout(workbench, chromium, width):
    with chromium.new_context(
        viewport={"width": width, "height": 900}, reduced_motion="reduce"
    ) as context:
        page = context.new_page()
        page.goto(workbench)
        page.keyboard.press("Tab")
        playwright.expect(
            page.get_by_role("link", name="Skip to content")
        ).to_be_focused()
        page.keyboard.press("Enter")
        for name in ("Run", "Results", "Scenarios"):
            link = page.get_by_role("navigation", name="Workbench").get_by_role(
                "link", name=name, exact=True
            )
            link.focus()
            page.keyboard.press("Enter")
            header = page.get_by_role("heading", level=1, name=name)
            playwright.expect(header).to_be_focused()
            assert page.evaluate(
                "document.documentElement.scrollWidth <= window.innerWidth"
            )


@pytest.mark.parametrize(
    "legacy", [False, True], ids=["saved-sidecar", "legacy-version"]
)
def test_flood_variant_keeps_evidence_after_reload(workbench, chromium, legacy):
    with chromium.new_context() as context:
        page = context.new_page()
        title = "Flood evidence audit variant"
        page.goto(workbench)
        page.get_by_role("link", name="Open run").wait_for()
        if legacy:
            scenario = page.request.get(
                workbench + "/api/v1/sim/scenarios/flood-v1"
            ).json()
            scenario.update(id="flood-v1-aabbccdd", title=title)
            page.evaluate(
                """(scenario) => new Promise((resolve, reject) => {
                    const opening = indexedDB.open('disasterops-workbench', 1);
                    opening.onsuccess = () => {
                        const db = opening.result;
                        const tx = db.transaction('versions', 'readwrite');
                        tx.objectStore('versions').put({
                            key: 'legacy-variant', source: 'variant', created: new Date().toISOString(), scenario
                        });
                        tx.oncomplete = () => { db.close(); resolve(); };
                        tx.onabort = () => { db.close(); reject(tx.error); };
                    };
                    opening.onerror = () => reject(opening.error);
                })""",
                scenario,
            )
        else:
            page.get_by_role("button", name="Clone and edit").click()
            page.get_by_label("Variant name").fill(title)
            page.get_by_role("button", name="Validate and save version").click()
            playwright.expect(
                page.get_by_text("New scenario version saved.")
            ).to_be_visible()
        page.reload()
        page.get_by_role("button", name=title, exact=False).click()
        page.get_by_role("link", name="Open run").click()
        with page.expect_response(
            lambda reply: reply.url.endswith("/api/v1/sim/runs")
        ) as run:
            page.get_by_role("button", name="Compare strategies").click()
        assert run.value.ok
        result = run.value.json()
        evidence = page.request.get(
            workbench + "/api/v1/sim/scenarios/flood-v1/observations"
        ).json()
        assert result["observations"] == {
            **evidence,
            "scenario_id": result["scenario"]["id"],
        }
        assisted = result["runs"]["agent-assisted"]
        assert assisted["summary"]["median_response_minutes"] == 13
        assert (
            sum(
                bool(event["details"].get("effective_priorities"))
                for event in assisted["timeline"]
            )
            == 3
        )


def test_invalid_observation_upload_does_not_block_optimizer_only_run(
    workbench, chromium
):
    with chromium.new_context() as context:
        page = context.new_page()
        page.goto(workbench)
        page.get_by_role("link", name="Open run").click()
        page.get_by_text("Advanced", exact=True).click()
        page.get_by_label("Observations JSON").set_input_files(
            {
                "name": "oversized.json",
                "mimeType": "application/json",
                "buffer": b" " * (64 * 1024 + 1),
            }
        )
        playwright.expect(
            page.get_by_text("Observations must be 64 KiB or smaller.")
        ).to_be_visible()
        playwright.expect(
            page.get_by_role("button", name="Compare strategies")
        ).to_be_disabled()
        page.get_by_label("Agent-assisted").uncheck()
        with page.expect_response(
            lambda reply: reply.url.endswith("/api/v1/sim/runs")
        ) as run:
            page.get_by_role("button", name="Compare strategies").click()
        assert run.value.ok
        assert set(run.value.json()["runs"]) == {"nearest-reachable", "ortools"}
        page.get_by_label("Agent-assisted").check()
        page.get_by_text("Advanced", exact=True).click()
        page.get_by_role("button", name="Clear observation file").click()
        playwright.expect(
            page.get_by_role("button", name="Compare strategies")
        ).to_be_enabled()


def test_browser_rejects_invalid_utf8_in_scenario_and_observation_files(
    workbench, chromium
):
    with chromium.new_context() as context:
        page = context.new_page()
        page.goto(workbench)
        page.get_by_role("link", name="Open run").wait_for()
        raw = (
            json.dumps(
                {
                    **json.loads(BUNDLED_SCENARIOS["flood-v1"].read_bytes()),
                    "title": "Invalid-XBYTE",
                }
            )
            .encode()
            .replace(b"XBYTE", b"\xff")
        )
        file = {
            "name": "invalid-utf8.json",
            "mimeType": "application/json",
            "buffer": raw,
        }
        page.locator("input[type=file]").set_input_files(file)
        playwright.expect(
            page.get_by_text("The JSON file must use valid UTF-8.")
        ).to_be_visible()
        playwright.expect(
            page.get_by_text("Scenario imported and validated.")
        ).to_have_count(0)
        page.get_by_role("link", name="Open run").click()
        page.get_by_text("Advanced", exact=True).click()
        page.get_by_label("Observations JSON").set_input_files(file)
        playwright.expect(
            page.get_by_text("The JSON file must use valid UTF-8.")
        ).to_be_visible()
        playwright.expect(
            page.get_by_role("button", name="Compare strategies")
        ).to_be_disabled()


def test_parallel_roads_and_interrupted_route_replay(workbench, chromium):
    scenario = {
        "schema_version": 1,
        "id": "parallel-replay",
        "title": "Parallel replay fixture",
        "seed": 42,
        "horizon_minutes": 10,
        "nodes": [
            {"id": "base", "x": 10, "y": 20},
            {"id": "site", "x": 55, "y": 35},
            {"id": "hospital", "x": 90, "y": 70},
        ],
        "edges": [
            {"id": "fast", "from_node": "base", "to_node": "site", "travel_minutes": 2},
            {
                "id": "backup",
                "from_node": "base",
                "to_node": "site",
                "travel_minutes": 3,
            },
            {
                "id": "transfer",
                "from_node": "site",
                "to_node": "hospital",
                "travel_minutes": 4,
            },
        ],
        "incidents": [
            {
                "id": "case",
                "node_id": "site",
                "arrival_minute": 1,
                "demand": 1,
                "urgency": "urgent",
                "required_capability": "water_rescue",
                "care_level": "general",
            },
        ],
        "teams": [
            {
                "id": "team",
                "node_id": "base",
                "capabilities": ["water_rescue"],
                "available": True,
            }
        ],
        "facilities": [
            {
                "id": "clinic",
                "node_id": "hospital",
                "care_levels": ["general"],
                "capacity": 1,
            }
        ],
        "events": [
            {
                "id": "fast-closed",
                "type": "road_status",
                "minute": 0,
                "edge_id": "fast",
                "closed": True,
            },
            {
                "id": "transfer-closed",
                "type": "road_status",
                "minute": 5,
                "edge_id": "transfer",
                "closed": True,
            },
        ],
    }
    with chromium.new_context() as context:
        page = context.new_page()
        page.add_init_script("""(() => {
            const canvas = CanvasRenderingContext2D.prototype;
            const originals = Object.fromEntries(
                ['scale', 'beginPath', 'moveTo', 'lineTo', 'stroke'].map(name => [name, canvas[name]])
            );
            window.roadStrokes = [];
            canvas.scale = function (...args) {
                if (this.canvas.className === 'mapCanvas') window.roadStrokes = [];
                return originals.scale.apply(this, args);
            };
            canvas.beginPath = function () {
                this.testPath = [];
                return originals.beginPath.call(this);
            };
            for (const method of ['moveTo', 'lineTo']) {
                canvas[method] = function (x, y) {
                    this.testPath?.push([x, y]);
                    return originals[method].call(this, x, y);
                };
            }
            canvas.stroke = function (...args) {
                if (this.canvas.className === 'mapCanvas' && this.testPath?.length === 2) {
                    window.roadStrokes.push({path: this.testPath, color: this.strokeStyle, dash: this.getLineDash()});
                }
                return originals.stroke.apply(this, args);
            };
        })();""")
        page.goto(workbench)
        page.locator("input[type=file]").set_input_files(
            {
                "name": "parallel.json",
                "mimeType": "application/json",
                "buffer": json.dumps(scenario).encode(),
            }
        )
        playwright.expect(
            page.get_by_role("heading", name="Parallel replay fixture")
        ).to_be_visible()
        page.get_by_role("link", name="Open run").click()
        page.get_by_label("OR-Tools").uncheck()
        page.get_by_label("Agent-assisted").uncheck()
        page.get_by_role("button", name="Run simulation", exact=True).click()
        page.get_by_role("slider", name="Simulation minute").fill("1")
        page.evaluate("window.roadStrokes = []")
        page.get_by_label("Inspect incident").select_option("case")
        page.wait_for_function(
            "window.roadStrokes.some(road => road.color === '#2563eb')"
        )
        strokes = page.evaluate("window.roadStrokes")
        closed = [road["path"] for road in strokes if road["dash"]]
        approach = [road["path"] for road in strokes if road["color"] == "#2563eb"]
        assert len(closed) == len(approach) == 1 and closed[0] != approach[0]
        page.evaluate("window.roadStrokes = []")
        page.get_by_role("slider", name="Simulation minute").fill("5")
        playwright.expect(page.locator(".incidentNote")).to_have_text(
            "Case · Interrupted at 5 min · road closed"
        )
        page.wait_for_function(
            "window.roadStrokes.filter(road => road.dash.length).length >= 2"
        )
        assert not page.evaluate(
            "window.roadStrokes.some(road => ['#2563eb', '#0f766e'].includes(road.color))"
        )
        page.get_by_role("slider", name="Simulation minute").fill("10")
        playwright.expect(page.locator(".incidentNote")).to_have_text(
            "Case · Unserved · facility unreachable"
        )
