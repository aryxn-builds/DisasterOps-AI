export const strategies = [
  "nearest-reachable",
  "ortools",
  "agent-assisted",
] as const;
export type Strategy = (typeof strategies)[number];
export const strategyLabels: Record<Strategy, string> = {
  "nearest-reachable": "Nearest reachable",
  ortools: "OR-Tools",
  "agent-assisted": "Agent-assisted",
};
export const strategyNotes: Record<Strategy, string> = {
  "nearest-reachable": "Greedy baseline",
  ortools: "Constrained optimization",
  "agent-assisted": "Fixture-informed priorities",
};
export type Urgency = "routine" | "urgent" | "critical";
export type Road = {
  id: string;
  from_node: string;
  to_node: string;
  travel_minutes: number;
};
export type RoadEvent = {
  id: string;
  minute: number;
  type: "road_status";
  edge_id: string;
  closed: boolean;
};
export type CapacityEvent = {
  id: string;
  minute: number;
  type: "facility_capacity";
  facility_id: string;
  capacity: number;
};
export type TeamEvent = {
  id: string;
  minute: number;
  type: "team_availability";
  team_id: string;
  available: boolean;
};
export type ScenarioEvent = RoadEvent | TeamEvent | CapacityEvent;
export type Scenario = {
  schema_version: 1;
  id: string;
  title: string;
  seed: number;
  horizon_minutes: number;
  nodes: Array<{ id: string; x: number; y: number }>;
  edges: Road[];
  incidents: Array<{
    id: string;
    node_id: string;
    arrival_minute: number;
    demand: number;
    urgency: Urgency;
    required_capability: string;
    care_level: string;
  }>;
  teams: Array<{
    id: string;
    node_id: string;
    capabilities: string[];
    available: boolean;
  }>;
  facilities: Array<{
    id: string;
    node_id: string;
    care_levels: string[];
    capacity: number;
  }>;
  events: ScenarioEvent[];
};
export type ScenarioSummary = Pick<
  Scenario,
  "id" | "title" | "seed" | "horizon_minutes"
> & {
  counts: { incidents: number; teams: number; facilities: number };
};
export type Issue = { loc: (string | number)[]; type: string; msg: string };
export type RunSummary = {
  total_incidents: number;
  served_incidents: number;
  unserved_incidents: number;
  eligible_demand: number;
  served_demand: number;
  median_response_minutes: number | null;
  p90_response_minutes: number | null;
};
export type Outcome = {
  incident_id: string;
  urgency: Urgency;
  demand: number;
  status: "served" | "unserved";
  reason: string | null;
  team_id: string | null;
  facility_id: string | null;
  first_response_minute: number | null;
  response_delay_minutes: number | null;
  complete_minute: number | null;
  approach_edges: string[];
  onward_edges: string[];
};
export type Attempt = {
  stage: string;
  provider: string;
  model: string | null;
  status: string;
};
export type Recommendation = {
  incident_id: string;
  urgency: Urgency;
  evidence_ids: string[];
};
export type TraceEvent = {
  minute: number;
  type: string;
  details: {
    incident_id?: string;
    team_id?: string;
    facility_id?: string;
    reason?: string;
    node_id?: string;
    status?: string;
    event?: ScenarioEvent;
    approach_edges?: string[];
    onward_edges?: string[];
    fallback_reason?: string | null;
    validation_issues?: Array<{ code: string; incident_id: string }>;
    dead_end_repair?: { protected_incident_id: string } | null;
    attempts?: Attempt[];
    effective_priorities?: Recommendation[];
    evidence_flags?: Record<string, string>;
    stale_evidence_ids?: string[];
  };
};
export type StrategyRun = {
  summary: RunSummary;
  incidents: Outcome[];
  timeline: TraceEvent[];
  manifest: {
    scenario_sha256: string;
    seed: number;
    strategy: Strategy;
    agent?: { requested_mode: string; agent_version: number };
  };
  csv: string;
};
export type Observations = {
  schema_version: 1;
  scenario_id: string;
  observations: Array<{
    id: string;
    incident_id: string;
    minute: number;
    urgency: Urgency | null;
  }>;
};
export type RunBundle = {
  scenario: Scenario;
  runs: Partial<Record<Strategy, StrategyRun>>;
  observations: Observations | null;
  comparison_id?: string;
};
export type Version = {
  key: string;
  scenario: Scenario;
  created: string;
  source: "variant" | "import";
  observations?: Observations | null;
};
export type HistoryEntry = {
  key: string;
  created: string;
  title: string;
  seed: number;
} & (
  | { status: "completed"; bundle: RunBundle }
  | { status: "failed"; error: string }
  | { status: "stored" | "running" }
);
export type View = "scenarios" | "run" | "results";

export const words = (value: string) => value.replaceAll("_", " ");
export const prettyId = (id: string) =>
  id.replaceAll("-", " ").replace(/^\w/, (letter) => letter.toUpperCase());
export const minuteLabel = (value: number | null | undefined) =>
  value == null ? "—" : `${value} min`;
