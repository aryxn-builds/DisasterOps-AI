from collections import defaultdict
from html import escape
from math import ceil
from statistics import median


def _number(value: float | None) -> str:
    return "—" if value is None else f"{value:.2f}".rstrip("0").rstrip(".")


def render_report(
    metrics: list[dict], paired: list[dict], delays: dict, command: str
) -> str:
    groups = defaultdict(list)
    for row in metrics:
        groups[row["variant"], row["arm"], row["effective_cohort"]].append(row)
    coverage_rows = []
    for key, rows in groups.items():
        variant, arm, cohort = map(escape, key)
        served = sum(row["served_demand"] for row in rows)
        eligible = sum(row["eligible_demand"] for row in rows)
        available = sum(row["available_team_minutes"] for row in rows)
        assigned = sum(row["assigned_team_minutes"] for row in rows)
        share = f"{100 * served / eligible:.1f}%" if eligible else "—"
        utilization = f"{100 * assigned / available:.1f}%" if available else "—"
        bar = (
            f'<meter min="0" max="{eligible}" value="{served}" aria-label="Served demand share"></meter> '
            if eligible
            else ""
        )
        samples = sorted(delays[key])
        mid = _number(median(samples)) if samples else "—"
        p90 = _number(samples[ceil(0.9 * len(samples)) - 1]) if samples else "—"
        coverage_rows.append(
            f"<tr><th scope='row'>{variant}</th><td>{arm}</td><td>{cohort}</td>"
            f"<td>{len(rows)}</td><td>{bar}{share} ({served}/{eligible})</td>"
            f"<td>{len(samples)}</td><td>{mid}</td><td>{p90}</td><td>{utilization}</td>"
            f"<td>{sum(row['unserved_incidents'] for row in rows)}</td>"
            f"<td>{sum(row['hard_constraint_violations'] for row in rows)}</td></tr>"
        )

    differences = defaultdict(list)
    for row in paired:
        differences[
            row["variant"], row["arm"], row["reference"], row["effective_cohort"]
        ].append(row)
    pair_rows = []
    for key, rows in differences.items():
        variant, arm, reference, cohort = map(escape, key)
        coverage = [
            row["delta_served_share"]
            for row in rows
            if row["delta_served_share"] is not None
        ]
        delay = [
            row["delta_p90_response_minutes"]
            for row in rows
            if row["delta_p90_response_minutes"] is not None
        ]
        changed = sum(row["changed_assignments"] for row in rows)
        coverage_delta = (
            _number(100 * sum(coverage) / len(coverage)) if coverage else "—"
        )
        delay_delta = _number(sum(delay) / len(delay)) if delay else "—"
        pair_rows.append(
            f"<tr><th scope='row'>{variant}</th><td>{arm}</td><td>{reference}</td><td>{cohort}</td>"
            f"<td>{len(rows)}</td><td>{coverage_delta}</td><td>{delay_delta}</td><td>{changed}</td></tr>"
        )

    return f"""<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Flood v1 research results</title>
<style>
  body {{ background: #fff; color: #161616; font: 16px/1.5 system-ui, sans-serif;
    margin: 2rem auto; max-width: 80rem; padding: 0 1rem; }}
  h1, h2 {{ line-height: 1.2; }} a {{ color: #124bb2; }}
  div[role=region] {{ overflow-x: auto; }} table {{ border-collapse: collapse; width: 100%; }}
  th, td {{ border-bottom: 1px solid #d8d8d8; padding: .5rem; text-align: left; }}
  meter {{ width: 5rem; accent-color: #124bb2; }} code {{ overflow-wrap: anywhere; }}
</style>
<main>
  <h1>Flood v1 research results</h1>
  <p>Synthetic disaster response simulation. Times are simulated minutes.</p>
  <h2 id="coverage">Coverage, response and utilization</h2>
  <p>Coverage and utilization use pooled counts. Response statistics pool served incidents only.
    Each variant reuses a fixed scenario across seeds. A seed affects solver selection where applicable.</p>
  <div role="region" aria-labelledby="coverage" tabindex="0"><table>
    <thead><tr><th scope="col">Variant</th><th scope="col">Arm</th><th scope="col">Cohort</th>
      <th scope="col">Runs</th><th scope="col">Demand served</th><th scope="col">Response samples</th>
      <th scope="col">Median</th><th scope="col">P90</th><th scope="col">Team utilization</th>
      <th scope="col">Unserved incidents</th><th scope="col">Assignment audit findings</th></tr></thead>
    <tbody>{"".join(coverage_rows)}</tbody>
  </table></div>
  <h2 id="paired">Matched comparisons</h2>
  <p>Differences are arm minus reference for the same variant and seed. The table averages
    defined pairs. Coverage changes use percentage points. Assignment changes include differences in
    status, team, facility, dispatch minute or route of the final incident outcome.</p>
  <div role="region" aria-labelledby="paired" tabindex="0"><table>
    <thead><tr><th scope="col">Variant</th><th scope="col">Arm</th><th scope="col">Reference</th>
      <th scope="col">Cohort</th><th scope="col">Pairs</th><th scope="col">Mean coverage change (pp)</th>
      <th scope="col">Mean P90 change (min)</th><th scope="col">Changed assignments</th></tr></thead>
    <tbody>{"".join(pair_rows)}</tbody>
  </table></div>
  <h2>Files and reproduction</h2>
  <ul>
    <li><a href="experiment.json">Experiment manifest</a></li>
    <li><a href="metrics.csv">Per-run metrics</a></li>
    <li><a href="paired-differences.csv">Per-seed paired differences</a></li>
    <li><a href="failure-cases.csv">Unserved incidents, interruptions, evidence flags and rejected decisions</a></li>
    <li><a href="priority-changes.csv">Validated priority changes and cited evidence</a></li>
  </ul>
  <p><code>{escape(command)}</code></p>
  <p>Fixture and rules runs use deterministic evidence handling. Any live Ollama results and
    fallbacks are grouped by effective cohort. Live replies and elapsed timings can vary.
    These scenarios support comparisons within Flood v1. The combined variant changes both
    operational disruptions and evidence, and the seed sweep reuses the same inputs.</p>
</main>
</html>
"""
