from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
    model_validator,
)
from pydantic_core import InitErrorDetails, PydanticCustomError

Identifier = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_-]{0,63}$")]
Title = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]
Minute = Annotated[int, Field(ge=0, le=1440)]
Capacity = Annotated[int, Field(ge=0, le=1000)]
Capability = Literal["water_rescue", "medical_transport"]
CareLevel = Literal["general", "critical"]
Urgency = Literal["routine", "urgent", "critical"]


class ScenarioInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Node(ScenarioInput):
    id: Identifier
    x: Annotated[int, Field(ge=0, le=100)]
    y: Annotated[int, Field(ge=0, le=100)]


class Edge(ScenarioInput):
    id: Identifier
    from_node: Identifier
    to_node: Identifier
    travel_minutes: Annotated[int, Field(ge=1, le=1440)]


class Incident(ScenarioInput):
    id: Identifier
    node_id: Identifier
    arrival_minute: Minute
    demand: Annotated[int, Field(ge=1, le=1000)]
    urgency: Urgency
    required_capability: Capability
    care_level: CareLevel


class Team(ScenarioInput):
    id: Identifier
    node_id: Identifier
    capabilities: Annotated[list[Capability], Field(min_length=1, max_length=2)]
    available: bool


class Facility(ScenarioInput):
    id: Identifier
    node_id: Identifier
    care_levels: Annotated[list[CareLevel], Field(min_length=1, max_length=2)]
    capacity: Capacity


class ScenarioEvent(ScenarioInput):
    id: Identifier
    minute: Minute


class RoadStatusEvent(ScenarioEvent):
    type: Literal["road_status"]
    edge_id: Identifier
    closed: bool


class TeamAvailabilityEvent(ScenarioEvent):
    type: Literal["team_availability"]
    team_id: Identifier
    available: bool


class FacilityCapacityEvent(ScenarioEvent):
    type: Literal["facility_capacity"]
    facility_id: Identifier
    capacity: Capacity


Event = Annotated[
    RoadStatusEvent | TeamAvailabilityEvent | FacilityCapacityEvent,
    Field(discriminator="type"),
]


def issue(code: str, message: str, *location: str | int) -> InitErrorDetails:
    return {"type": PydanticCustomError(code, message), "loc": location, "input": None}


class Scenario(ScenarioInput):
    schema_version: Annotated[int, Field(ge=1, le=1)]
    id: Identifier
    title: Title
    seed: Annotated[int, Field(ge=0, le=2_147_483_647)]
    horizon_minutes: Annotated[int, Field(ge=1, le=1440)]
    nodes: Annotated[list[Node], Field(min_length=1, max_length=200)]
    edges: Annotated[list[Edge], Field(max_length=1000)]
    incidents: Annotated[list[Incident], Field(max_length=200)]
    teams: Annotated[list[Team], Field(max_length=100)]
    facilities: Annotated[list[Facility], Field(max_length=100)]
    events: Annotated[list[Event], Field(max_length=500)]

    @model_validator(mode="after")
    def validate_references(self):
        errors = []
        identifiers = {}
        for collection in (
            "nodes",
            "edges",
            "incidents",
            "teams",
            "facilities",
            "events",
        ):
            seen = set()
            for index, record in enumerate(getattr(self, collection)):
                if record.id in seen:
                    errors.append(
                        issue(
                            "duplicate_id",
                            "ID must be unique within its list",
                            collection,
                            index,
                            "id",
                        )
                    )
                seen.add(record.id)
            identifiers[collection] = seen

        references = (
            ("edges", "from_node", "nodes"),
            ("edges", "to_node", "nodes"),
            ("incidents", "node_id", "nodes"),
            ("teams", "node_id", "nodes"),
            ("facilities", "node_id", "nodes"),
        )
        for collection, field, target in references:
            for index, record in enumerate(getattr(self, collection)):
                if getattr(record, field) not in identifiers[target]:
                    errors.append(
                        issue(
                            "unknown_reference",
                            f"Reference must identify an entry in {target}",
                            collection,
                            index,
                            field,
                        )
                    )

        for index, edge in enumerate(self.edges):
            if edge.from_node == edge.to_node:
                errors.append(
                    issue(
                        "self_loop",
                        "A road edge must lead to a different node",
                        "edges",
                        index,
                        "to_node",
                    )
                )

        for collection, field in (
            ("teams", "capabilities"),
            ("facilities", "care_levels"),
        ):
            for index, record in enumerate(getattr(self, collection)):
                values = getattr(record, field)
                if len(set(values)) != len(values):
                    errors.append(
                        issue(
                            "duplicate_value",
                            "Values must be unique",
                            collection,
                            index,
                            field,
                        )
                    )

        for index, incident in enumerate(self.incidents):
            if incident.arrival_minute > self.horizon_minutes:
                errors.append(
                    issue(
                        "outside_horizon",
                        "Arrival must be within the scenario horizon",
                        "incidents",
                        index,
                        "arrival_minute",
                    )
                )

        for index, event in enumerate(self.events):
            if event.minute > self.horizon_minutes:
                errors.append(
                    issue(
                        "outside_horizon",
                        "Event must be within the scenario horizon",
                        "events",
                        index,
                        "minute",
                    )
                )
            field, target = {
                "road_status": ("edge_id", "edges"),
                "team_availability": ("team_id", "teams"),
                "facility_capacity": ("facility_id", "facilities"),
            }[event.type]
            if getattr(event, field) not in identifiers[target]:
                errors.append(
                    issue(
                        "unknown_reference",
                        f"Reference must identify an entry in {target}",
                        "events",
                        index,
                        field,
                    )
                )
        if errors:
            raise ValidationError.from_exception_data(type(self).__name__, errors)
        return self


class ScenarioCounts(BaseModel):
    nodes: int
    edges: int
    incidents: int
    teams: int
    facilities: int
    events: int


class ScenarioSummary(BaseModel):
    id: str
    title: str
    schema_version: Literal[1]
    seed: int
    horizon_minutes: int
    counts: ScenarioCounts

    @classmethod
    def from_scenario(cls, scenario: Scenario):
        return cls(
            id=scenario.id,
            title=scenario.title,
            schema_version=scenario.schema_version,
            seed=scenario.seed,
            horizon_minutes=scenario.horizon_minutes,
            counts=ScenarioCounts(
                nodes=len(scenario.nodes),
                edges=len(scenario.edges),
                incidents=len(scenario.incidents),
                teams=len(scenario.teams),
                facilities=len(scenario.facilities),
                events=len(scenario.events),
            ),
        )
