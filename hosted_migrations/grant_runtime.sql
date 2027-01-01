-- Run as the migration owner after creating sim_runtime as a non-owner login.
GRANT USAGE ON SCHEMA simulator TO sim_runtime;
GRANT SELECT ON simulator.comparison_gate TO sim_runtime;
GRANT UPDATE (id) ON simulator.comparison_gate TO sim_runtime;
GRANT SELECT, INSERT ON simulator.scenarios, simulator.scenario_versions,
    simulator.comparisons, simulator.strategy_runs TO sim_runtime;
GRANT UPDATE (listed, source) ON simulator.scenario_versions TO sim_runtime;
GRANT UPDATE (status, finished, failure_code) ON simulator.comparisons TO sim_runtime;
