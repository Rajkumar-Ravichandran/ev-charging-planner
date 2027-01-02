# Changelog

## 2027-01-02

- Added an independent stop-subset oracle test for robust planning across cost, carbon, and time objectives. It checks the selected shared station set, worst-case value, scenario plans, and deterministic tie-break result.

## 2027-01-01

- Added deterministic worst-case planning across explicit stress cases. Users can test higher energy use, reserve changes, station outages, and price, carbon, or power changes.
- Added a shared candidate-stop search with an explicit combination limit and scenario-specific charge plans.
- Added a robust CLI example and checks against the existing Pareto optimizer.
- Added an optional pytest extra for a project development environment.
