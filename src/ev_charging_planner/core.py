"""Exact discretized Pareto planner for a fixed corridor and station snapshot."""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Iterable


def _is_finite(value: float) -> bool:
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _finite_nonnegative(name: str, value: float, *, positive: bool = False) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number")  # noqa: TRY004 - input contract errors
    if not _is_finite(value) or value < 0 or (positive and value == 0):
        qualifier = "positive" if positive else "non-negative"
        raise ValueError(f"{name} must be finite and {qualifier}; got {value!r}")


@dataclass(frozen=True, slots=True)
class ChargeCurveBand:
    """Maximum battery-side kW applies until ``up_to_soc`` (fraction of capacity)."""

    up_to_soc: float
    max_power_kw: float

    def __post_init__(self) -> None:
        if (
            isinstance(self.up_to_soc, bool)
            or not isinstance(self.up_to_soc, (int, float))
            or not _is_finite(self.up_to_soc)
            or not 0 < self.up_to_soc <= 1
        ):
            raise ValueError("charge curve SOC thresholds must be in (0, 1]")
        _finite_nonnegative("charge curve power", self.max_power_kw, positive=True)


@dataclass(frozen=True, slots=True)
class Vehicle:
    capacity_kwh: float
    start_kwh: float
    reserve_kwh: float
    consumption_kwh_per_mile: float
    max_charge_kw: float
    charging_efficiency: float
    charge_curve: tuple[ChargeCurveBand, ...]

    def __post_init__(self) -> None:
        for name in ("capacity_kwh", "start_kwh", "reserve_kwh", "consumption_kwh_per_mile", "max_charge_kw"):
            _finite_nonnegative(name, getattr(self, name), positive=name in {"capacity_kwh", "consumption_kwh_per_mile", "max_charge_kw"})
        if (
            isinstance(self.charging_efficiency, bool)
            or not isinstance(self.charging_efficiency, (int, float))
            or not _is_finite(self.charging_efficiency)
            or not 0 < self.charging_efficiency <= 1
        ):
            raise ValueError("charging_efficiency must be finite and in (0, 1]")
        if not 0 <= self.reserve_kwh <= self.start_kwh <= self.capacity_kwh:
            raise ValueError("require reserve_kwh <= start_kwh <= capacity_kwh")
        if not self.charge_curve or self.charge_curve[-1].up_to_soc != 1:
            raise ValueError("charge curve must be nonempty and end at SOC 1.0")
        thresholds = [band.up_to_soc for band in self.charge_curve]
        if thresholds != sorted(set(thresholds)):
            raise ValueError("charge curve thresholds must be strictly increasing")


@dataclass(frozen=True, slots=True)
class Station:
    station_id: str
    mile: float
    drive_minute: float
    max_power_kw: float
    price_per_kwh: float
    carbon_g_per_kwh: float
    overhead_minutes: float = 0

    def __post_init__(self) -> None:
        if not self.station_id.strip():
            raise ValueError("station_id cannot be empty")
        for name in ("mile", "drive_minute", "max_power_kw", "price_per_kwh", "carbon_g_per_kwh", "overhead_minutes"):
            _finite_nonnegative(name, getattr(self, name), positive=name == "max_power_kw")


@dataclass(frozen=True, slots=True)
class Route:
    distance_miles: float
    drive_minutes: float
    stations: tuple[Station, ...]

    def __post_init__(self) -> None:
        _finite_nonnegative("distance_miles", self.distance_miles, positive=True)
        _finite_nonnegative("drive_minutes", self.drive_minutes, positive=True)
        if any(s.mile <= 0 or s.mile >= self.distance_miles for s in self.stations):
            raise ValueError("stations must be strictly inside the route endpoints")
        if any(s.drive_minute > self.drive_minutes for s in self.stations):
            raise ValueError("station drive time cannot exceed total route drive time")
        if list(self.stations) != sorted(self.stations, key=lambda s: (s.mile, s.station_id)):
            raise ValueError("stations must be ordered by route mile")
        if len({s.station_id for s in self.stations}) != len(self.stations):
            raise ValueError("station IDs must be unique")
        if any(a.mile == b.mile for a, b in zip(self.stations, self.stations[1:])):
            raise ValueError("station route-mile positions must be unique")
        if any(a.drive_minute > b.drive_minute for a, b in zip(self.stations, self.stations[1:])):
            raise ValueError("station drive times must be nondecreasing")


@dataclass(frozen=True, slots=True)
class Stop:
    station_id: str
    arrival_kwh: float
    departure_kwh: float
    battery_added_kwh: float
    grid_energy_kwh: float
    charge_minutes: float
    cost: float
    carbon_kg: float


@dataclass(frozen=True, slots=True)
class Plan:
    stops: tuple[Stop, ...]
    cost: float
    carbon_kg: float
    elapsed_minutes: float
    destination_kwh: float


@dataclass(frozen=True, slots=True)
class _Label:
    soc_units: int
    cost: float
    carbon_kg: float
    charge_minutes: float
    stops: tuple[Stop, ...] = field(default_factory=tuple)


def _ceil_units(energy: float, quantum: float) -> int:
    return max(0, math.ceil(energy / quantum - 1e-12))


def _charge_time_minutes(vehicle: Vehicle, station: Station, start: float, end: float) -> float:
    """Integrate piecewise constant charging power over battery-side energy."""
    if end <= start:
        return 0.0
    power_cap = min(vehicle.max_charge_kw, station.max_power_kw)
    lower = start / vehicle.capacity_kwh
    upper = end / vehicle.capacity_kwh
    cursor = lower
    minutes = 0.0
    for band in vehicle.charge_curve:
        edge = min(upper, band.up_to_soc)
        if edge > cursor:
            power = min(power_cap, band.max_power_kw)
            minutes += (edge - cursor) * vehicle.capacity_kwh / power * 60
            cursor = edge
        if cursor >= upper:
            break
    if cursor + 1e-12 < upper:
        raise ValueError("charge curve does not cover requested SOC")
    return minutes


def _dominates(a: _Label, b: _Label) -> bool:
    return (
        a.soc_units >= b.soc_units
        and a.cost <= b.cost + 1e-10
        and a.carbon_kg <= b.carbon_kg + 1e-10
        and a.charge_minutes <= b.charge_minutes + 1e-10
        and (a.soc_units > b.soc_units or a.cost < b.cost - 1e-10 or a.carbon_kg < b.carbon_kg - 1e-10 or a.charge_minutes < b.charge_minutes - 1e-10)
    )


def _insert_frontier(frontier: list[_Label], candidate: _Label) -> bool:
    if any(_dominates(existing, candidate) or existing == candidate for existing in frontier):
        return False
    frontier[:] = [existing for existing in frontier if not _dominates(candidate, existing)]
    frontier.append(candidate)
    return True


def plan_route(route: Route, vehicle: Vehicle, *, energy_quantum_kwh: float = 0.5, max_labels: int = 250_000) -> tuple[Plan, ...]:
    """Return the exact Pareto frontier for the chosen conservative SOC quantum.

    Dominance is applied only at the same route point and accounts for remaining SOC.
    A state or charge-target expansion limit breach is an explicit error; labels are never
    silently discarded. The limit also bounds work spent enumerating charge targets.
    """
    _finite_nonnegative("energy_quantum_kwh", energy_quantum_kwh, positive=True)
    if isinstance(max_labels, bool) or not isinstance(max_labels, int) or max_labels < 1:
        raise ValueError("max_labels must be a positive integer")
    quantum = energy_quantum_kwh
    capacity_units = math.floor(vehicle.capacity_kwh / quantum + 1e-12)
    reserve_units = _ceil_units(vehicle.reserve_kwh, quantum)
    start_units = math.floor(vehicle.start_kwh / quantum + 1e-12)
    if start_units < reserve_units:
        return ()

    nodes: tuple[Station | None, ...] = (None, *route.stations, None)
    miles = [0.0, *(s.mile for s in route.stations), route.distance_miles]
    drive_times = [0.0, *(s.drive_minute for s in route.stations), route.drive_minutes]
    arrivals: list[list[_Label]] = [[] for _ in nodes]
    arrivals[0].append(_Label(start_units, 0.0, 0.0, 0.0))
    generated = 1
    expansions = 0

    for i, node in enumerate(nodes[:-1]):
        if not arrivals[i]:
            continue
        departures: list[_Label] = []
        for label in tuple(arrivals[i]):
            if node is None:
                departures.append(label)
                continue
            arrival_kwh = label.soc_units * quantum
            for target_units in range(label.soc_units, capacity_units + 1):
                expansions += 1
                if expansions > max_labels:
                    raise RuntimeError(
                        f"search exceeded max_labels={max_labels}; reduce energy quantum or route size"
                    )
                target_kwh = target_units * quantum
                added = target_kwh - arrival_kwh
                if added <= 1e-12:
                    departures.append(label)
                    continue
                grid = added / vehicle.charging_efficiency
                session_minutes = _charge_time_minutes(vehicle, node, arrival_kwh, target_kwh) + node.overhead_minutes
                stop = Stop(node.station_id, arrival_kwh, target_kwh, added, grid, session_minutes, grid * node.price_per_kwh, grid * node.carbon_g_per_kwh / 1000)
                departures.append(_Label(target_units, label.cost + stop.cost, label.carbon_kg + stop.carbon_kg, label.charge_minutes + session_minutes, label.stops + (stop,)))

        for j in range(i + 1, len(nodes)):
            leg_miles = miles[j] - miles[i]
            required_units = reserve_units + _ceil_units(leg_miles * vehicle.consumption_kwh_per_mile, quantum)
            for departure in departures:
                if departure.soc_units < required_units:
                    continue
                remaining = departure.soc_units - _ceil_units(leg_miles * vehicle.consumption_kwh_per_mile, quantum)
                if remaining < reserve_units:
                    continue
                arrival = _Label(remaining, departure.cost, departure.carbon_kg, departure.charge_minutes, departure.stops)
                frontier = arrivals[j]
                if _insert_frontier(frontier, arrival):
                    generated += 1
                    if generated > max_labels:
                        raise RuntimeError(f"search exceeded max_labels={max_labels}; reduce energy quantum or route size")

    plans: list[Plan] = []
    for label in arrivals[-1]:
        plan = Plan(label.stops, label.cost, label.carbon_kg, route.drive_minutes + label.charge_minutes, label.soc_units * quantum)
        if any(_plan_dominates(existing, plan) or existing == plan for existing in plans):
            continue
        plans = [existing for existing in plans if not _plan_dominates(plan, existing)]
        plans.append(plan)
    return tuple(sorted(plans, key=lambda p: (p.cost, p.carbon_kg, p.elapsed_minutes, tuple(s.station_id for s in p.stops), p.destination_kwh)))


def _plan_dominates(a: Plan, b: Plan) -> bool:
    return (
        a.cost <= b.cost + 1e-10 and a.carbon_kg <= b.carbon_kg + 1e-10 and a.elapsed_minutes <= b.elapsed_minutes + 1e-10
        and (a.cost < b.cost - 1e-10 or a.carbon_kg < b.carbon_kg - 1e-10 or a.elapsed_minutes < b.elapsed_minutes - 1e-10)
    )
