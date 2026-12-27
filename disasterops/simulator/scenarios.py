from pathlib import Path

from pydantic import ValidationError

from .schema import Scenario

MAX_SCENARIO_BYTES = 256 * 1024
BUNDLED_SCENARIOS = {"flood-v1": Path(__file__).with_name("fixtures") / "flood-v1.json"}


def load_scenario(path: Path) -> Scenario:
    with path.open("rb") as source:
        raw = source.read(MAX_SCENARIO_BYTES + 1)
    if len(raw) > MAX_SCENARIO_BYTES:
        raise ValueError("Scenario exceeds the 256 KiB limit")
    return Scenario.model_validate_json(raw)


def validation_issues(error: ValidationError) -> list[dict]:
    """Keep field locations while avoiding submitted values in error responses."""
    issues = []
    for item in error.errors(
        include_context=False, include_input=False, include_url=False
    ):
        code = item["type"]
        location = item["loc"]
        message = item["msg"]
        if code == "extra_forbidden":
            location = location[:-1]
        elif code == "union_tag_invalid":
            location = (*location, "type")
            message = "Unsupported event type"
        elif code == "json_invalid":
            message = "Invalid JSON"
        elif code == "literal_error":
            message = "Value is outside the allowed set"
        issues.append({"loc": location, "type": code, "msg": message})
    return issues
