# EV Charging Planner — Product and Engineering Plan

**Status:** Approved project; implementation starts with a deterministic offline optimization core.
**Scope owner:** this repository only.
**Primary user:** an EV driver planning a known road trip who wants to compare feasible charging plans by money, estimated electricity emissions, and elapsed time.

## Product thesis

The product takes a route supplied by the user, a vehicle's usable battery and charging behavior, and a local snapshot of compatible charging sites with explicit price and carbon assumptions. It returns feasible charging-stop sequences and the Pareto frontier across charging cost, estimated CO₂e, and trip time. Every result includes its energy/SOC trace, assumptions, source vintages, and limitations.

The product does **not** claim live station availability, live traffic, charger queues, guaranteed prices, or marginal grid-emissions optimization. Those require suitable timely inputs. It must never silently substitute zero for unknown price, emissions, or travel time.

## Existing-plan check and research decision

The only plan located in the requested parent folder is its social-media-skills `PLAN.md`; it does not describe this project. No EV-charging plan was found in the Documents searches performed before creation.

The data research supports a local-file product, with clear limits:

1. The DOE Alternative Fuels Data Center (AFDC) offers current and historical station downloads. Its station records can include connector types, charging-unit power and port data, access/status, and power-sharing metadata. Downloads are manually requested through a form; the product will not call an API or require a key. Station records change over time and do not provide a reliable public charging price or live occupancy signal.
2. EPA eGRID publishes annual average output-emissions rates by state, balancing authority, and eGRID subregion. The current page reviewed lists eGRID2023, revised through June 12, 2025. These are annual average factors, not hourly marginal emissions. They are appropriate only when clearly labeled as a regional average estimate.
3. EIA-930 provides downloadable hourly balancing-authority operations and estimated CO₂ data. Its reporting uses each authority's chosen time convention, has daylight-saving edge cases, can be revised, and EIA cautions about data quality. A later adapter can ingest a local EIA export while retaining timezone, vintage, and quality flags; it must not call hourly average emissions “marginal.”
4. DOE/NREL's U.S. Utility Rate Database (URDB) exposes approved-rate bulk CSV/GZ and JSON/GZ downloads. EIA explicitly says it does not publish individual utility tariffs or peak/off-peak retail rates and distinguishes average retail prices from tariffs. URDB is a candidate local input for utility/home tariffs, not for a public DC fast-charge network's retail price. Provider prices require a user-supplied station-price overlay or a separately licensed source.
5. U.S. Census TIGER/Line roads are downloadable geometry, but geometry alone is not a turn-restriction-, traffic-, or EV-route-aware routing service. Version 1 therefore accepts a route's cumulative miles and drive minutes as input instead of pretending a road shapefile is a production router.

First-party source links and caveats are recorded in [`docs/DATA_SOURCES.md`](docs/DATA_SOURCES.md).

## User workflow

1. Prepare a route file with total miles/time and compatible charging sites positioned by cumulative route mile and drive minute.
2. Provide vehicle battery capacity, starting charge, reserve, consumption estimate, maximum charging power, and charging curve.
3. Provide each candidate station's power, price per grid kWh, CO₂e intensity per grid kWh, currency/unit, and provenance. The input is a dated local snapshot.
4. Run the CLI offline. It either returns “no feasible plan” with validation context or emits a stable, machine-readable set of nondominated plans.
5. Compare cheapest, lowest-emission, and fastest choices, including stop-by-stop arrival/departure SOC, energy purchased, session time, cost, and emissions. No plan is presented as best overall without an explicit preference rule.

## Optimization contract

### Inputs and units

- Route distance: miles; cumulative drive time: minutes.
- Battery energy: kWh stored in the vehicle; consumption: kWh/mile at the battery.
- Charger and vehicle limits: kW; station price: currency/grid-kWh; carbon factor: g CO₂e/grid-kWh.
- Charging efficiency converts battery kWh added into grid kWh purchased.
- Reserve SOC is a hard constraint at every route point, including arrival at destination.
- Candidate stations must already be confirmed compatible with the selected vehicle, connector, access, and minimum required power. Unknown compatibility is excluded pending review.
- Missing station price or carbon factor is invalid input for a three-objective comparison. No zero/default substitution.

### Charging and route model

- Route is a fixed ordered corridor. Stations have unique increasing route-mile positions and cumulative drive minutes. The planner selects stops and charge targets; it does not choose roads.
- Battery capacity and charge level are represented on a configurable energy quantum. Start SOC is rounded down, reserve and leg consumption are rounded up, so quantization is conservative. Reports state the quantum.
- Charging sessions integrate a piecewise SoC charging curve, bounded by vehicle and station power, and apply a station overhead. Grid energy is battery energy added divided by charging efficiency.
- Stop cost is grid kWh × station price; estimated CO₂e is grid kWh × station intensity; elapsed time is route drive time plus charging and configured stop overhead. Queue, traffic variation, weather, elevation, cabin loads, and battery temperature are outside the initial contract.

### Search and outputs

- Use a forward label-setting dynamic program over route points and discretized SOC.
- A label records cost, estimated CO₂e, elapsed time, SOC, energy, and stop history.
- At the same route point, a label can dominate another only if it is no worse on all three objectives and has at least as much remaining SOC. This preserves feasible future choices.
- Return only nondominated destination labels, deterministically sorted. The Pareto set may contain multiple plans; no arbitrary weighted score hides tradeoffs.
- If state growth exceeds a documented safety bound, fail explicitly rather than dropping labels and claiming an exact frontier.

## Data and reproducibility contract

- No API key, network call, hosted service, or background refresh is part of the application.
- Synthetic scenarios and tests are committed; public source data is manually acquired and stays outside Git unless a small redistributable excerpt is explicitly reviewed.
- Each user snapshot records provider, retrieval date, source URL, license/terms note, source vintage, checksum, timezone, unit conversions, and transformation version.
- A scenario is self-contained JSON. The same scenario, Python version, and package version produce byte-stable JSON output (excluding no volatile timestamps because the core records none).
- Input validation rejects non-finite/negative values, invalid orderings, duplicate IDs, impossible SOC bounds, malformed curves, and missing optimization inputs.

## Milestones

### M0 — Scope and source contract (this document)

- Finalize the useful problem, input boundary, source evidence, and honest model limitations.
- No implementation claims until tests and a reproducible demo exist.

### M1 — Offline optimization core (this checkpoint)

- Dataclasses with strict validation, conservative SOC discretization, charge-curve integration, Pareto dynamic programming, JSON scenario loading, and CLI output.
- Synthetic demo demonstrates feasible low-cost/low-carbon, middle-ground, and faster alternatives.
- Tests cover feasibility, reserve/capacity boundaries, charge taper and efficiency, cost/carbon/time arithmetic, nondominance, infeasibility, malformed inputs, and deterministic output.

### M2 — Public-data import and provenance

- Add schema-validated import of a user-downloaded AFDC station snapshot and an explicit station-price overlay. Keep raw input outside Git by default.
- Add EPA eGRID annual regional-factor import with correct units and explicit annual-average labeling.
- Add a provenance manifest/checksum and audit report for excluded stations, missing price/emissions, unknown access, incompatible connectors, duplicate sites, and stale snapshots.
- Prefer standard-library CSV/JSON parsing. Add geospatial dependencies only if a proven workflow requires them.

### M3 — Time-varying local profiles

- Define local hourly tariff and carbon-intensity tables with explicit IANA timezone and source vintage.
- Support EIA-930 exports with hour-ending conventions, DST repeated/missing-hour handling, data gaps, revisions, and estimate labels. Treat unknown/missing intervals as unknown, not zero.
- Extend the optimizer's time state only after a reference-oracle suite establishes boundary correctness. Add utility tariff parsing from URDB as a separate module and state precisely which tariff clauses are unsupported.

### M4 — Route and usability layer

- Accept GPX/GeoJSON route geometry plus a locally supplied route-time profile; project stations onto the route corridor, expose detour distance/time, and retain a reviewable station match report.
- Evaluate Census TIGER/Line only as a local geometry input; do not label it a complete driving router without turn restrictions, access restrictions, and speed/time evidence.
- Add a compact offline HTML report with an accessible Pareto comparison and SOC timeline after input schemas and optimizer are stable.

### M5 — Validation and interview evidence

- Benchmark small/medium/large corridor scenarios with fixed files, checksums, runtime, peak memory, and search-state counts.
- Compare optimizer outputs against an independent brute-force oracle on seeded small networks and report frontier coverage.
- Run sensitivity analysis for consumption, reserve, charger availability, price, carbon factor, and energy quantum. Separate data uncertainty from optimizer correctness.
- Provide a bounded deterministic stress-case mode that tests explicit consumption, reserve, station outage, price, carbon, and power changes against a shared candidate-stop set.
- Publish only after review; publishing is outside this task.

## Acceptance gates

- Every reported plan passes an independent stop-by-stop energy and reserve replay.
- No reachable station gaps or connector mismatch can become a feasible route.
- Grid energy, charge losses, charging curve time, stop overhead, cost, and emissions reconcile within documented floating tolerance.
- Pareto output contains no dominated plan and matches the brute-force oracle for small synthetic graphs.
- Reordering equivalent input rows cannot change results; ties are stable.
- Missing/unknown cost or emissions never appears as a zero-cost/zero-carbon plan.
- CLI is fully offline, has clear errors and nonzero exit for invalid input or infeasible trip, and writes no user data unless an output path is explicitly supplied.
- All tests use synthetic data and do not require credentials, external services, network, or GitHub Actions.

## Risks and decisions to revisit

| Risk | Handling |
|---|---|
| AFDC stations may be closed, private, stale, shared-power, or incompatible | Snapshot timestamp, access/status filters, connector check, sharing caveat, and user review; no live availability claim |
| Public DCFC tariffs are not in AFDC or EIA retail averages | Require provider/user price overlay and report missing values; do not substitute a utility average |
| Annual eGRID factors hide hourly variation and are not marginal | Label as annual average; add hourly EIA profile as an optional local input later |
| Hour-ending timezones and DST create ambiguous/missing hours | Preserve source timezone semantics and reject unresolved ambiguous keys |
| Fixed route omits traffic and detour uncertainty | Inputs expose route-time and candidate detour; v1 reports estimates and does not route live |
| Discretization can make a narrow feasible route look infeasible | Conservative rounding, configurable quantum, sensitivity report, and explicit quantization limitation |
| Pareto frontier can grow rapidly | Dominance pruning and explicit state cap with failure; never silently truncate |
| Data download terms or source license change | Verify source terms before importer/data redistribution; keep user snapshots out of Git |
