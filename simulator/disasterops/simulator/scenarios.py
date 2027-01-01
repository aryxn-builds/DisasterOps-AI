import json
from pathlib import Path

from pydantic import ValidationError

from .schema import Scenario, issue

MAX_SCENARIO_BYTES = 256 * 1024
BUNDLED_SCENARIOS = {"flood-v1": Path(__file__).with_name("fixtures") / "flood-v1.json"}


class _ObjectPairs(list):
    """Distinguish JSON objects from arrays while retaining duplicate keys."""


_SCHEMA = Scenario.model_json_schema()
_FIELD_NAMES = frozenset(
    field
    for model in (_SCHEMA, *_SCHEMA.get("$defs", {}).values())
    for field in model.get("properties", {})
)


def _check_keys(
    value: object, fields: frozenset[str], location: tuple[str | int, ...] = ()
) -> None:
    if isinstance(value, _ObjectPairs):
        seen: set[str] = set()
        for key, child in value:
            child_location = (*location, key if key in fields else "<unknown>")
            if key in seen:
                raise ValidationError.from_exception_data(
                    "Scenario",
                    [
                        issue(
                            "duplicate_key", "Duplicate JSON property", *child_location
                        )
                    ],
                )
            seen.add(key)
            _check_keys(child, fields, child_location)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _check_keys(child, fields, (*location, index))


def check_json_keys(
    raw: bytes | bytearray, extra_fields: frozenset[str] = frozenset()
) -> None:
    try:
        parsed = json.loads(
            raw.decode("utf-8"), object_pairs_hook=_ObjectPairs, parse_int=str
        )
        _check_keys(parsed, _FIELD_NAMES | extra_fields)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
        raise ValidationError.from_exception_data(
            "Scenario", [issue("json_invalid", "Invalid JSON")]
        ) from None


def parse_scenario(raw: bytes | bytearray) -> Scenario:
    """Reject ambiguous object keys before running strict scenario validation."""
    check_json_keys(raw)
    return Scenario.model_validate_json(raw)


def load_scenario(path: Path) -> Scenario:
    with path.open("rb") as source:
        raw = source.read(MAX_SCENARIO_BYTES + 1)
    if len(raw) > MAX_SCENARIO_BYTES:
        raise ValueError("Scenario exceeds the 256 KiB limit")
    return parse_scenario(raw)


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
