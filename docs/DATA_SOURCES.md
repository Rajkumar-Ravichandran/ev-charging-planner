# Official public data sources

Research checked on **2026-12-12**. The application remains offline: the user obtains files from the source websites and supplies them locally. The project does not call an API or need a key.

## Candidate inputs

| Input | Official source and useful fields | Correct use | Important limits |
|---|---|---|---|
| Public charging sites | [DOE AFDC data downloads](https://afdc.energy.gov/data_download/new) and [station field descriptions](https://afdc.energy.gov/data_download/alt_fuel_stations_format) | Candidate station IDs, coordinates, access/status, EV connector types, charging unit/port information, power, and power-sharing metadata | AFDC updates continuously. Its download page requires contact/use information and agreement to terms. It does not promise live operational status, queue length, or retail charging price. A human can download a selected snapshot; record its download date and filters. |
| Annual regional CO₂e factor | [EPA eGRID summary data](https://www.epa.gov/egrid/summary-data), [eGRID detailed data](https://www.epa.gov/egrid/detailed-data), [technical guide](https://www.epa.gov/system/files/documents/2025-01/egrid2023_technical_guide.pdf) | Regional average emissions factor by eGRID subregion, state, or balancing authority; eGRID2023 values are published in lb/MWh | The page reviewed lists eGRID2023, released Jan. 15, 2025, with revision 2 on June 12, 2025. Annual average generation-based rates are not hourly or marginal emissions; geography may not uniquely determine a provider's service territory. Convert lb/MWh to g/kWh and retain factor vintage and level. |
| Hourly regional carbon profile | [EIA-930 data overview/download notes](https://www.eia.gov/electricity/930-content/about.html) | Optional locally downloaded hourly balancing-authority CO₂ estimates; EIA says the series starts July 1, 2018 and provides downloadable CSV/XLSX options | BA reporting time conventions differ; DST can yield 23/25-hour days, duplicate/missing records occur, and the published data may be revised or imputed. EIA cautions about quality. These are estimated regional averages, not a claim about marginal emissions. Store the exact timezone and source vintage. |
| Utility/home tariff | [EIA tariff FAQ](https://www.eia.gov/tools/faqs/faq.php?id=20&t=1), [DOE/NLR URDB bulk download](https://apps.openei.org/USURDB/), [OEDI dataset description](https://data.openei.org/submissions/5) | Optional local time-of-use energy schedule when the driver supplies the serving utility/rate; URDB offers approved-rate CSV/GZ and JSON/GZ bulk downloads | EIA says it does not publish individual tariffs or peak/off-peak prices and distinguishes average retail price from tariff. URDB schedules may include tiers, demand charges, seasons, and fixed fees; the planner must reject unsupported clauses instead of treating a partial parse as a complete bill. This does not supply public DCFC retail prices. |
| Road geometry (later milestone) | [U.S. Census TIGER/Line roads](https://www.census.gov/geographies/mapping-files/time-series/geo/tiger-line-file.2025.html) and [road layer documentation](https://www.census.gov/cgi-bin/geo/shapefiles/index.php?layergroup=Roads&year=2024) | Local geometry/crosswalk input for a future route-corridor workflow | TIGER is geometry, not a turnkey routing graph: it does not by itself provide turn restrictions, reliable travel times, charger detours, or current road closures. M1 accepts an already defined route and its drive-time profile.

## Data policy

- No source data is downloaded automatically, checked into Git, or uploaded anywhere by the planner.
- Prefer a small, user-selected regional extract over national bulk data.
- Keep source file, retrieval date, provider URL, selected filters, unit, timezone, data vintage, and SHA-256 in a local manifest.
- Station metadata, station prices, utility tariff, and grid carbon factor are separate inputs with separate provenance. Never infer one from another.
- For public charging, require an explicit station-price overlay. EIA state average prices are not used as a substitute.
- Emissions are labeled by method (annual average eGRID or estimated hourly EIA-930), region, year, and unit. The result is not described as marginal avoided emissions.
