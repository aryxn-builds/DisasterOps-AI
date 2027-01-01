import asyncio
from pathlib import Path

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from .browser_runs import MAX_RUN_BYTES, BrowserRunRequest, execute_browser_run
from .engine import RunTimeLimit
from .scenarios import (
    BUNDLED_SCENARIOS,
    MAX_SCENARIO_BYTES,
    check_json_keys,
    load_scenario,
    parse_scenario,
    validation_issues,
)
from .schema import Scenario, ScenarioSummary
from .workbench_assets import WORKBENCH, workbench_policy

PREFIX = "/api/v1/sim"
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
RUN_FIELDS = frozenset(BrowserRunRequest.model_fields)


async def read_json_body(request: Request, limit: int, limit_message: str) -> bytearray:
    content_type = (
        request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    )
    if content_type != "application/json":
        raise HTTPException(415, "Expected application/json")
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > limit:
            raise HTTPException(413, limit_message)
        raw.extend(chunk)
    return raw


def create_app() -> FastAPI:
    app = FastAPI(
        title="DisasterOps AI Simulator",
        version="0.4.0",
        docs_url=None,
        redoc_url=None,
    )
    run_lock = asyncio.Lock()
    build_index = WORKBENCH / "index.html"
    has_build = build_index.is_file() and (WORKBENCH / "_next").is_dir()
    if has_build:
        app.mount(
            "/_next",
            StaticFiles(directory=WORKBENCH / "_next"),
            name="workbench-assets",
        )
    index = build_index if has_build else Path(__file__).with_name("index.html")
    policy = (
        workbench_policy(index)
        if has_build
        else (
            "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'"
        )
    )

    @app.get("/", include_in_schema=False)
    def home():
        return FileResponse(
            index,
            headers={
                "Content-Security-Policy": policy,
                "X-Content-Type-Options": "nosniff",
            },
        )

    app.include_router(catalogue_router())

    @app.post(
        PREFIX + "/runs",
        description="Run selected strategies locally with fixture-only agent assistance.",
    )
    async def create_run(request: Request) -> dict:
        origin = request.headers.get("origin")
        local_origin = f"{request.url.scheme}://{request.url.netloc}"
        if (
            request.client is None
            or request.client.host not in LOOPBACK_HOSTS
            or request.url.hostname not in LOOPBACK_HOSTS
            or (origin is not None and origin != local_origin)
        ):
            raise HTTPException(
                403, "Browser runs are available from the local workbench only"
            )
        raw = await read_json_body(
            request, MAX_RUN_BYTES, "Run request exceeds the 321 KiB limit"
        )
        if run_lock.locked():
            raise HTTPException(
                429, "Another local simulation is running. Try again when it finishes."
            )
        async with run_lock:

            def run() -> dict:
                check_json_keys(raw, RUN_FIELDS)
                return execute_browser_run(BrowserRunRequest.model_validate_json(raw))

            try:
                return await run_in_threadpool(run)
            except ValidationError as error:
                raise HTTPException(422, validation_issues(error)) from None
            except ValueError as error:
                raise HTTPException(422, str(error)) from None
            except RunTimeLimit as error:
                raise HTTPException(504, str(error)) from None

    return app


def catalogue_router() -> APIRouter:
    router = APIRouter(prefix=PREFIX)

    @router.get("/scenarios")
    def list_scenarios() -> list[ScenarioSummary]:
        return [
            ScenarioSummary.from_scenario(load_scenario(path))
            for path in BUNDLED_SCENARIOS.values()
        ]

    @router.get("/scenarios/{scenario_id}")
    def get_scenario(scenario_id: str) -> Scenario:
        path = BUNDLED_SCENARIOS.get(scenario_id)
        if path is None:
            raise HTTPException(404, "Unknown bundled scenario")
        return load_scenario(path)

    @router.get("/scenarios/flood-v1/observations")
    def get_flood_observations() -> dict:
        from .agents import FLOOD_OBSERVATIONS, load_observations

        scenario = load_scenario(BUNDLED_SCENARIOS["flood-v1"])
        return load_observations(scenario, FLOOD_OBSERVATIONS).model_dump(mode="json")

    @router.get("/schema")
    def get_schema() -> dict:
        return Scenario.model_json_schema()

    @router.post(
        "/scenarios/validate",
        description="Validate an application/json scenario without storing it. See GET /api/v1/sim/schema.",
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {"application/json": {"schema": {"type": "object"}}},
            }
        },
    )
    async def validate_scenario(request: Request) -> ScenarioSummary:
        raw = await read_json_body(
            request, MAX_SCENARIO_BYTES, "Scenario exceeds the 256 KiB limit"
        )
        try:
            scenario = await run_in_threadpool(parse_scenario, raw)
        except ValidationError as error:
            raise HTTPException(422, validation_issues(error)) from None
        return ScenarioSummary.from_scenario(scenario)

    return router
