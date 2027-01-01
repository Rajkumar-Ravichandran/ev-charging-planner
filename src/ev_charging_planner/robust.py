"""Deterministic worst-case planning over explicit, user-defined stress cases."""

from __future__ import annotations

from dataclasses import dataclass, replace
import itertools
import math
from typing import Any

from .core import Plan, Route, Station, Vehicle, plan_route
from .scenario import parse_scenario


_OBJECTIVES = {
    "cost": lambda plan: plan.cost,
    "carbon": lambda plan: plan.carbon_kg,
    "time": lambda plan: plan.elapsed_minutes,
}


@dataclass(frozen=True, slots=True)
class StressCase:
    name: str
    consumption_multiplier: float = 1.0
    reserve_kwh: float | None = None
    unavailable_station_ids: tuple[str, ...] = ()
    price_multiplier: float = 1.0
    carbon_multiplier: float = 1.0
    power_multiplier: float = 1.0


@dataclass(frozen=True, slots=True)
class CasePlan:
    name: str
    plan: Plan


@dataclass(frozen=True, slots=True)
class RobustResult:
    objective: str
    worst_case_value: float
    selected_stations: tuple[str, ...]
    case_plans: tuple[CasePlan, ...]
    combinations_evaluated: int


def load_robust_scenario(data: Any) -> tuple[Route, Vehicle, float, tuple[StressCase, ...], str, int, int]:
    expected = {"base", "stress_cases", "objective", "max_stops", "max_combinations"}
    if not isinstance(data, dict) or set(data) != expected:
        raise ValueError(f"robust scenario must contain exactly {', '.join(sorted(expected))}")
    route, vehicle, quantum = parse_scenario(data["base"])
    if not isinstance(data["stress_cases"], list) or not data["stress_cases"]:
        raise ValueError("stress_cases must be a nonempty array")
    cases = tuple(_parse_case(item, index) for index, item in enumerate(data["stress_cases"]))
    if len({case.name for case in cases}) != len(cases):
        raise ValueError("stress case names must be unique")
    known_ids = {station.station_id for station in route.stations}
    for case in cases:
        unknown = set(case.unavailable_station_ids) - known_ids
        if unknown:
            raise ValueError(f"stress case {case.name!r} names unknown stations: {sorted(unknown)}")
    objective = data["objective"]
    if not isinstance(objective, str) or objective not in _OBJECTIVES:
        raise ValueError("objective must be one of: cost, carbon, time")
    max_stops = _positive_int(data["max_stops"], "max_stops", allow_zero=True)
    if max_stops > len(route.stations):
        raise ValueError("max_stops cannot exceed the number of base stations")
    max_combinations = _positive_int(data["max_combinations"], "max_combinations")
    count = sum(math.comb(len(route.stations), size) for size in range(max_stops + 1))
    if count > max_combinations:
        raise ValueError(f"stop search needs {count} combinations, over max_combinations={max_combinations}")
    return route, vehicle, quantum, cases, objective, max_stops, max_combinations


def robust_plan(
    route: Route,
    vehicle: Vehicle,
    cases: tuple[StressCase, ...],
    *,
    energy_quantum_kwh: float,
    objective: str = "cost",
    max_stops: int,
    max_combinations: int = 5000,
) -> RobustResult | None:
    """Minimize the selected worst-case metric over one shared stop set.

    Each stress case can choose its own charge amounts and can skip a shared
    candidate stop. The route and candidate stop set remain common. The search
    is exhaustive within the declared stop and SOC discretization bounds.
    """
    if not isinstance(objective, str) or objective not in _OBJECTIVES:
        raise ValueError("objective must be one of: cost, carbon, time")
    _positive_int(max_stops, "max_stops", allow_zero=True)
    _positive_int(max_combinations, "max_combinations")
    if max_stops > len(route.stations):
        raise ValueError("max_stops cannot exceed the number of route stations")
    if not cases:
        raise ValueError("at least one stress case is required")
    total = sum(math.comb(len(route.stations), size) for size in range(max_stops + 1))
    if total > max_combinations:
        raise ValueError(f"stop search needs {total} combinations, over max_combinations={max_combinations}")

    metric = _OBJECTIVES[objective]
    best_key: tuple[float, float, float, float, tuple[str, ...]] | None = None
    best_result: RobustResult | None = None
    evaluated = 0
    for size in range(max_stops + 1):
        for chosen in itertools.combinations(route.stations, size):
            evaluated += 1
            selected_ids = tuple(station.station_id for station in chosen)
            picked: list[CasePlan] = []
            for case in cases:
                case_route, case_vehicle = _apply_case(route, vehicle, chosen, case)
                plans = plan_route(case_route, case_vehicle, energy_quantum_kwh=energy_quantum_kwh)
                if not plans:
                    break
                plan = min(plans, key=lambda candidate: (metric(candidate), candidate.cost, candidate.carbon_kg, candidate.elapsed_minutes))
                picked.append(CasePlan(case.name, plan))
            if len(picked) != len(cases):
                continue
            values = [metric(item.plan) for item in picked]
            key = (max(values), sum(item.plan.cost for item in picked), sum(item.plan.carbon_kg for item in picked), sum(item.plan.elapsed_minutes for item in picked), selected_ids)
            if best_key is None or key < best_key:
                best_key = key
                best_result = RobustResult(objective, key[0], selected_ids, tuple(picked), evaluated)
    if best_result is not None:
        return replace(best_result, combinations_evaluated=evaluated)
    return None


def _apply_case(route: Route, vehicle: Vehicle, chosen: tuple[Station, ...], case: StressCase) -> tuple[Route, Vehicle]:
    stations = tuple(
        replace(
            station,
            max_power_kw=station.max_power_kw * case.power_multiplier,
            price_per_kwh=station.price_per_kwh * case.price_multiplier,
            carbon_g_per_kwh=station.carbon_g_per_kwh * case.carbon_multiplier,
        )
        for station in chosen
        if station.station_id not in case.unavailable_station_ids
    )
    case_route = Route(route.distance_miles, route.drive_minutes, stations)
    case_vehicle = replace(
        vehicle,
        consumption_kwh_per_mile=vehicle.consumption_kwh_per_mile * case.consumption_multiplier,
        reserve_kwh=vehicle.reserve_kwh if case.reserve_kwh is None else case.reserve_kwh,
    )
    return case_route, case_vehicle


def _parse_case(data: Any, index: int) -> StressCase:
    required = {"name", "consumption_multiplier", "reserve_kwh", "unavailable_station_ids", "price_multiplier", "carbon_multiplier", "power_multiplier"}
    if not isinstance(data, dict) or set(data) != required:
        raise ValueError(f"stress_cases[{index}] must contain exactly {', '.join(sorted(required))}")
    name = data["name"]
    if not isinstance(name, str) or not name.strip():
        raise ValueError(f"stress_cases[{index}].name must be a nonempty string")
    ids = data["unavailable_station_ids"]
    if not isinstance(ids, list) or any(not isinstance(value, str) or not value for value in ids) or len(set(ids)) != len(ids):
        raise ValueError(f"stress_cases[{index}].unavailable_station_ids must be unique nonempty strings")
    return StressCase(
        name.strip(),
        _number(data["consumption_multiplier"], f"stress_cases[{index}].consumption_multiplier", positive=True),
        None if data["reserve_kwh"] is None else _number(data["reserve_kwh"], f"stress_cases[{index}].reserve_kwh"),
        tuple(ids),
        _number(data["price_multiplier"], f"stress_cases[{index}].price_multiplier"),
        _number(data["carbon_multiplier"], f"stress_cases[{index}].carbon_multiplier"),
        _number(data["power_multiplier"], f"stress_cases[{index}].power_multiplier", positive=True),
    )


def _number(value: Any, name: str, *, positive: bool = False) -> float:
    try:
        finite = math.isfinite(value)
    except (OverflowError, TypeError):
        finite = False
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not finite:
        raise ValueError(f"{name} must be a finite number")
    if value < 0 or (positive and value == 0):
        raise ValueError(f"{name} must be {'positive' if positive else 'non-negative'}")
    return float(value)


def _positive_int(value: Any, name: str, *, allow_zero: bool = False) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < (0 if allow_zero else 1):
        qualifier = "non-negative" if allow_zero else "positive"
        raise ValueError(f"{name} must be a {qualifier} integer")
    return value
