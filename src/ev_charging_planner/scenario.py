"""Strict JSON scenario loading; values are explicit and never inferred."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .core import ChargeCurveBand, Route, Station, Vehicle


def load_scenario(path: str | Path) -> tuple[Route, Vehicle, float]:
    with Path(path).open(encoding="utf-8") as stream:
        data = json.load(stream, parse_constant=_reject_constant)
    return parse_scenario(data)


def parse_scenario(data: Any) -> tuple[Route, Vehicle, float]:
    """Parse one strict scenario object from already-decoded JSON."""
    if not isinstance(data, dict) or set(data) != {"route", "vehicle", "energy_quantum_kwh"}:
        raise ValueError("scenario must contain exactly route, vehicle, and energy_quantum_kwh")
    route_data = data["route"]
    vehicle_data = data["vehicle"]
    _keys(route_data, {"distance_miles", "drive_minutes", "stations"}, "route")
    _keys(vehicle_data, {"capacity_kwh", "start_kwh", "reserve_kwh", "consumption_kwh_per_mile", "max_charge_kw", "charging_efficiency", "charge_curve"}, "vehicle")
    if not isinstance(route_data["stations"], list):
        raise ValueError("route.stations must be an array")
    if not isinstance(vehicle_data["charge_curve"], list):
        raise ValueError("vehicle.charge_curve must be an array")
    stations = []
    for i, station in enumerate(route_data["stations"]):
        _keys(station, {"station_id", "mile", "drive_minute", "max_power_kw", "price_per_kwh", "carbon_g_per_kwh", "overhead_minutes"}, f"stations[{i}]")
        stations.append(Station(**station))
    curve = tuple(ChargeCurveBand(**band) for band in vehicle_data["charge_curve"])
    vehicle_data = {**vehicle_data, "charge_curve": curve}
    return Route(route_data["distance_miles"], route_data["drive_minutes"], tuple(stations)), Vehicle(**vehicle_data), data["energy_quantum_kwh"]


def _keys(value: Any, expected: set[str], where: str) -> None:
    if not isinstance(value, dict):
        raise ValueError(f"{where} must be an object")
    actual = set(value)
    if actual != expected:
        raise ValueError(f"{where} keys differ: missing={sorted(expected-actual)}, extra={sorted(actual-expected)}")


def _reject_constant(value: str) -> None:
    raise ValueError(f"non-standard JSON numeric constant {value!r} is not allowed")
