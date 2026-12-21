import math

import pytest

from ev_charging_planner.core import ChargeCurveBand, Route, Station, Vehicle, plan_route


def vehicle(**overrides):
    values = dict(
        capacity_kwh=40,
        start_kwh=24,
        reserve_kwh=4,
        consumption_kwh_per_mile=0.4,
        max_charge_kw=120,
        charging_efficiency=0.8,
        charge_curve=(ChargeCurveBand(0.5, 80), ChargeCurveBand(1.0, 40)),
    )
    values.update(overrides)
    return Vehicle(**values)


def station(name="s", mile=40, drive=40, power=100, price=0.5, carbon=300, overhead=5):
    return Station(name, mile, drive, power, price, carbon, overhead)


def test_feasible_charge_calculations_respect_efficiency_curve_and_overhead():
    route = Route(80, 80, (station(mile=40),))
    plans = plan_route(route, vehicle(), energy_quantum_kwh=2)
    assert plans
    for plan in plans:
        assert plan.destination_kwh >= 4
        assert all(stop.arrival_kwh >= 4 for stop in plan.stops)
    stop = next(p.stops[0] for p in plans if p.stops)
    assert stop.battery_added_kwh == pytest.approx(stop.departure_kwh - stop.arrival_kwh)
    assert stop.grid_energy_kwh == pytest.approx(stop.battery_added_kwh / 0.8)
    assert stop.cost == pytest.approx(stop.grid_energy_kwh * 0.5)
    assert stop.carbon_kg == pytest.approx(stop.grid_energy_kwh * 300 / 1000)
    assert stop.charge_minutes >= 5


def test_reserve_is_enforced_on_each_leg_and_infeasible_route_is_empty():
    # Full battery cannot bridge the first leg with the required reserve.
    route = Route(100, 100, (station(mile=80),))
    assert plan_route(route, vehicle(start_kwh=20), energy_quantum_kwh=2) == ()


def test_unreachable_gap_between_stations_is_infeasible():
    route = Route(180, 180, (station("a", 60), station("b", 120, 120)))
    assert plan_route(route, vehicle(), energy_quantum_kwh=2) == ()


def test_returns_only_nondominated_plans_with_deterministic_order():
    route = Route(80, 80, (station(price=0.1, carbon=900, power=30), station("clean", 50, 50, 120, 0.8, 50, 0)))
    plans = plan_route(route, vehicle(start_kwh=24), energy_quantum_kwh=2)
    assert plans
    for i, a in enumerate(plans):
        for j, b in enumerate(plans):
            if i != j:
                assert not (a.cost <= b.cost and a.carbon_kg <= b.carbon_kg and a.elapsed_minutes <= b.elapsed_minutes and (a.cost < b.cost or a.carbon_kg < b.carbon_kg or a.elapsed_minutes < b.elapsed_minutes))
    assert plans == plan_route(route, vehicle(start_kwh=24), energy_quantum_kwh=2)


@pytest.mark.parametrize("kwargs", [
    {"capacity_kwh": float("nan")},
    {"start_kwh": 41},
    {"capacity_kwh": 10**1000},
    {"reserve_kwh": 25},
    {"charging_efficiency": 0},
    {"charge_curve": (ChargeCurveBand(0.8, 40),)},
])
def test_vehicle_rejects_invalid_values(kwargs):
    with pytest.raises(ValueError):
        vehicle(**kwargs)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("capacity_kwh", True),
        ("start_kwh", False),
        ("consumption_kwh_per_mile", True),
        ("charging_efficiency", True),
        ("charge_curve", True),
    ],
)
def test_vehicle_rejects_boolean_numeric_values(field, value):
    with pytest.raises(ValueError):
        if field == "charge_curve":
            ChargeCurveBand(value, 40)
        else:
            vehicle(**{field: value})


def test_route_rejects_duplicate_ids_unsorted_sites_and_bad_time():
    with pytest.raises(ValueError, match="unique"):
        Route(100, 100, (station("x", 20, 20), station("x", 40, 40)))
    with pytest.raises(ValueError, match="ordered"):
        Route(100, 100, (station("later", 50, 50), station("earlier", 30, 30)))
    with pytest.raises(ValueError, match="nondecreasing"):
        Route(100, 100, (station("a", 30, 40), station("b", 50, 20)))


def test_energy_quantum_rounding_is_conservative():
    route = Route(40, 40, ())
    v = vehicle(capacity_kwh=20, start_kwh=20, reserve_kwh=4, consumption_kwh_per_mile=0.401)
    assert plan_route(route, v, energy_quantum_kwh=2) == ()


def test_state_limit_fails_explicitly():
    route = Route(80, 80, (station(),))
    with pytest.raises(RuntimeError, match="max_labels"):
        plan_route(route, vehicle(), energy_quantum_kwh=1, max_labels=1)


def test_state_limit_rejects_oversized_soc_grid_before_charge_expansion():
    route = Route(80, 80, (station(),))
    with pytest.raises(RuntimeError, match="max_labels=100"):
        plan_route(route, vehicle(), energy_quantum_kwh=1e-6, max_labels=100)


def test_state_limit_rejects_soc_grid_ratio_overflow():
    route = Route(80, 80, (station(),))
    with pytest.raises(RuntimeError, match="max_labels=100"):
        plan_route(route, vehicle(), energy_quantum_kwh=1e-320, max_labels=100)


@pytest.mark.parametrize("max_labels", [0, -1, 1.5, True, "2"])
def test_max_labels_must_be_a_positive_integer(max_labels):
    with pytest.raises(ValueError, match="max_labels must be a positive integer"):
        plan_route(Route(40, 40, ()), vehicle(), max_labels=max_labels)


def test_one_station_matches_independent_exhaustive_charge_target_oracle():
    v = vehicle(
        capacity_kwh=20, start_kwh=16, reserve_kwh=2,
        consumption_kwh_per_mile=0.5, charging_efficiency=1.0,
        max_charge_kw=20, charge_curve=(ChargeCurveBand(1.0, 20),),
    )
    site = station(mile=10, drive=10, power=20, price=0.5, carbon=200, overhead=0)
    route = Route(35, 35, (site,))
    # Arrival SOC is 11 kWh after conservative 1 kWh-quantized leg use.
    # Enumerate every departure target independently; all three charging
    # objectives scale with purchased energy, so the least feasible target wins.
    arrival = 16 - math.ceil(10 * 0.5)
    required_departure = 2 + math.ceil(25 * 0.5)
    candidates = []
    for target in range(arrival, 21):
        if target - math.ceil(25 * 0.5) < 2:
            continue
        added = target - arrival
        grid = added
        candidates.append((grid * 0.5, grid * 0.2, 35 + added / 20 * 60))
    oracle = min(candidates)
    plans = plan_route(route, v, energy_quantum_kwh=1)
    best = min((p.cost, p.carbon_kg, p.elapsed_minutes) for p in plans)
    assert required_departure >= arrival
    assert best == pytest.approx(oracle)


def test_two_station_frontier_matches_exhaustive_charge_target_oracle():
    from itertools import product

    def dominates(a, b):
        no_worse = all(left <= right + 1e-10 for left, right in zip(a[:3], b[:3]))
        better = any(left < right - 1e-10 for left, right in zip(a[:3], b[:3]))
        return no_worse and better

    def exhaustive(route, v, quantum):
        reserve = math.ceil(v.reserve_kwh / quantum - 1e-12)
        capacity = math.floor(v.capacity_kwh / quantum + 1e-12)
        results = []

        def visit(index, soc_units, cost, carbon, charge_minutes):
            if index == len(route.stations):
                final_use = math.ceil(
                    (route.distance_miles - route.stations[-1].mile)
                    * v.consumption_kwh_per_mile / quantum - 1e-12
                )
                final_soc = soc_units - final_use
                if final_soc >= reserve:
                    results.append((cost, carbon, route.drive_minutes + charge_minutes, final_soc * quantum))
                return

            site = route.stations[index]
            previous_mile = 0 if index == 0 else route.stations[index - 1].mile
            leg_use = math.ceil(
                (site.mile - previous_mile) * v.consumption_kwh_per_mile / quantum - 1e-12
            )
            arrival = soc_units - leg_use
            if arrival < reserve:
                return
            for departure in range(arrival, capacity + 1):
                added = (departure - arrival) * quantum
                grid = added / v.charging_efficiency
                power = min(v.max_charge_kw, site.max_power_kw)
                session = 0 if added == 0 else added / power * 60 + site.overhead_minutes
                visit(
                    index + 1,
                    departure,
                    cost + grid * site.price_per_kwh,
                    carbon + grid * site.carbon_g_per_kwh / 1000,
                    charge_minutes + session,
                )

        visit(0, math.floor(v.start_kwh / quantum + 1e-12), 0, 0, 0)
        frontier = []
        for result in results:
            if any(dominates(existing, result) for existing in frontier):
                continue
            frontier = [existing for existing in frontier if not dominates(result, existing)]
            frontier.append(result)
        return sorted(tuple(round(value, 8) for value in row) for row in frontier)

    for prices in product((0.1, 0.4, 0.8), repeat=2):
        sites = (
            station("a", 10, 10, 30, prices[0], prices[0] * 500, 1),
            station("b", 20, 20, 20, prices[1], (1 - prices[1]) * 500, 2),
        )
        route = Route(30, 30, sites)
        v = vehicle(
            capacity_kwh=8,
            start_kwh=8,
            reserve_kwh=1,
            consumption_kwh_per_mile=0.5,
            charging_efficiency=1.0,
            max_charge_kw=30,
            charge_curve=(ChargeCurveBand(1.0, 30),),
        )
        actual = sorted(
            (round(plan.cost, 8), round(plan.carbon_kg, 8), round(plan.elapsed_minutes, 8), plan.destination_kwh)
            for plan in plan_route(route, v, energy_quantum_kwh=1)
        )
        assert actual == exhaustive(route, v, 1)
