# EV Charging Planner

Offline route charging analysis that exposes the tradeoff between charging cost, estimated electricity CO₂e, and elapsed driving plus charging time. It accepts a fixed route and explicit local station inputs; it does not claim to route roads or know live charger conditions.

## Run the included scenario

Python 3.12+; runtime uses only the standard library.

```sh
python -m ev_charging_planner examples/demo.json
```

From a source checkout, set the package path if it is not installed:

```sh
PYTHONPATH=src python3 -B -m ev_charging_planner examples/demo.json
```

From the repository root, create an isolated development environment and install the test extra with `python3.14 -m venv .venv` followed by `.venv/bin/python -m pip install '.[test]'`. Run tests with `.venv/bin/python -m pytest`. `pyproject.toml` adds `src/` to the import path. Runtime code and the small PEP 517 wheel backend use only Python's standard library. The test extra contains pytest only. The local backend builds wheels; it does not support editable installs.

The JSON output is deterministic for the same scenario and package version. Exit code 2 indicates infeasibility or invalid input. `--output result.json` writes only to the explicit path.

## Stress-case planning

`examples/robust-demo.json` shows an optional worst-case analysis for explicit stress cases. Run it with:

```sh
PYTHONPATH=src python3 -B -m ev_charging_planner examples/robust-demo.json --robust
```

The planner searches every shared candidate-stop subset up to `max_stops`. Each stress case can then choose its own charge amounts and skip candidate stops. Cases can set a higher consumption multiplier or reserve, or name unavailable stations and apply price, carbon, and power multipliers. The selected objective is the maximum case cost, carbon, or elapsed time. Ties use total cost, carbon, time, then station IDs.

This is a deterministic exhaustive search over the existing conservative SOC grid. `max_combinations` bounds the number of stop subsets before search starts. The existing Pareto label limit still applies inside each case. These are user-defined stress cases, not forecasts or probabilities. A robust result is conditional on the route, vehicle, station snapshot, stress cases, and energy quantum supplied by the user.

## Input contract

See [`examples/demo.json`](examples/demo.json) for the schema. Route distances and drive times are cumulative. Candidate stations must already be compatible and in route order. Price is currency per grid kWh; carbon is grams CO₂e per grid kWh. These must be sourced explicitly; missing values are errors. Energy consumed is battery-side kWh, while charging losses are included when calculating grid energy and price/emissions. SOC uses a conservative configurable energy quantum, and reserve is enforced on every leg.

The core returns all nondominated plans for its discretized model. It does not use a blended score to hide tradeoffs. Cost units follow the supplied price currency. Carbon factors are assumed average-grid estimates, never marginal avoided emissions.

## Scope and data caveats

This first release is a rigorous optimization core, not a live trip service. It omits traffic, road choice, detours, queues, weather, elevation, battery temperature, and live station status. An operator supplies station data and provenance. Public-data acquisition and source limitations are detailed in [`docs/DATA_SOURCES.md`](docs/DATA_SOURCES.md); the product plan and acceptance gates are in [`PLAN.md`](PLAN.md).
