"""Strict JSON scenario loading; values are explicit and never inferred."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .core import ChargeCurveBand, Route, Station, Vehicle


def load_scenario(path: str | Path) -> tuple[Route, Vehicle, float]:
    with Path(path).open(encoding="utf-8") as stream:
        data = json.load(stream, parse_constant=_reject_constant)
    if not isinstance(data, dict) or set(data) != {"route", "vehicle", "energy_quantum_kwh"}:
        raise ValueError("scenario must contain exactly route, vehicle, and energy_quantum_kwh")
    _number(data["energy_quantum_kwh"], "energy_quantum_kwh")
    route_data = data["route"]
    vehicle_data = data["vehicle"]
    _keys(route_data, {"distance_miles", "drive_minutes", "stations"}, "route")
    _keys(vehicle_data, {"capacity_kwh", "start_kwh", "reserve_kwh", "consumption_kwh_per_mile", "max_charge_kw", "charging_efficiency", "charge_curve"}, "vehicle")
    for name in ("distance_miles", "drive_minutes"):
        _number(route_data[name], f"route.{name}")
    if not isinstance(route_data["stations"], list):
        raise ValueError("route.stations must be an array")
    for name in ("capacity_kwh", "start_kwh", "reserve_kwh", "consumption_kwh_per_mile", "max_charge_kw", "charging_efficiency"):
        _number(vehicle_data[name], f"vehicle.{name}")
    if not isinstance(vehicle_data["charge_curve"], list):
        raise ValueError("vehicle.charge_curve must be an array")
    stations = []
    for i, station in enumerate(route_data["stations"]):
        _keys(station, {"station_id", "mile", "drive_minute", "max_power_kw", "price_per_kwh", "carbon_g_per_kwh", "overhead_minutes"}, f"stations[{i}]")
        for name in ("mile", "drive_minute", "max_power_kw", "price_per_kwh", "carbon_g_per_kwh", "overhead_minutes"):
            _number(station[name], f"stations[{i}].{name}")
        if not isinstance(station["station_id"], str):
            raise ValueError(f"stations[{i}].station_id must be a string")
        stations.append(Station(**station))
    curve_bands = []
    for i, band in enumerate(vehicle_data["charge_curve"]):
        _keys(band, {"up_to_soc", "max_power_kw"}, f"vehicle.charge_curve[{i}]")
        for name in ("up_to_soc", "max_power_kw"):
            _number(band[name], f"vehicle.charge_curve[{i}].{name}")
        curve_bands.append(ChargeCurveBand(**band))
    curve = tuple(curve_bands)
    vehicle_data = {**vehicle_data, "charge_curve": curve}
    return Route(route_data["distance_miles"], route_data["drive_minutes"], tuple(stations)), Vehicle(**vehicle_data), data["energy_quantum_kwh"]


def _keys(value: Any, expected: set[str], where: str) -> None:
    if not isinstance(value, dict):
        raise ValueError(f"{where} must be an object")
    actual = set(value)
    if actual != expected:
        raise ValueError(f"{where} keys differ: missing={sorted(expected-actual)}, extra={sorted(actual-expected)}")


def _number(value: Any, where: str) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{where} must be a JSON number")


def _reject_constant(value: str) -> None:
    raise ValueError(f"non-standard JSON numeric constant {value!r} is not allowed")
