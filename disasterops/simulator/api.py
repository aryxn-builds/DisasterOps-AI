from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from .scenarios import (
    BUNDLED_SCENARIOS,
    MAX_SCENARIO_BYTES,
    load_scenario,
    parse_scenario,
    validation_issues,
)
from .schema import Scenario, ScenarioSummary

PREFIX = "/api/v1/sim"


def create_app() -> FastAPI:
    app = FastAPI(
        title="DisasterOps AI Simulator",
        version="0.1.0",
        docs_url=None,
        redoc_url=None,
    )

    @app.get("/", include_in_schema=False)
    def home():
        return FileResponse(
            Path(__file__).with_name("index.html"),
            headers={
                "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'",
                "X-Content-Type-Options": "nosniff",
            },
        )

    @app.get(PREFIX + "/scenarios")
    def list_scenarios() -> list[ScenarioSummary]:
        return [
            ScenarioSummary.from_scenario(load_scenario(path))
            for path in BUNDLED_SCENARIOS.values()
        ]

    @app.get(PREFIX + "/scenarios/{scenario_id}")
    def get_scenario(scenario_id: str) -> Scenario:
        path = BUNDLED_SCENARIOS.get(scenario_id)
        if path is None:
            raise HTTPException(404, "Unknown bundled scenario")
        return load_scenario(path)

    @app.get(PREFIX + "/schema")
    def get_schema() -> dict:
        return Scenario.model_json_schema()

    @app.post(
        PREFIX + "/scenarios/validate",
        description="Validate an application/json scenario without storing it. See GET /api/v1/sim/schema.",
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {"application/json": {"schema": {"type": "object"}}},
            }
        },
    )
    async def validate_scenario(request: Request) -> ScenarioSummary:
        content_type = (
            request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        )
        if content_type != "application/json":
            raise HTTPException(415, "Expected application/json")
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw) + len(chunk) > MAX_SCENARIO_BYTES:
                raise HTTPException(413, "Scenario exceeds the 256 KiB limit")
            raw.extend(chunk)
        try:
            scenario = await run_in_threadpool(parse_scenario, raw)
        except ValidationError as error:
            raise HTTPException(422, validation_issues(error)) from None
        return ScenarioSummary.from_scenario(scenario)

    return app
