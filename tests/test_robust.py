from dataclasses import replace
import itertools
import json
from operator import attrgetter
from pathlib import Path

import pytest

from ev_charging_planner.cli import main
from ev_charging_planner.core import plan_route
from ev_charging_planner.robust import load_robust_scenario, robust_plan
from ev_charging_planner.scenario import load_scenario


ROOT = Path(__file__).resolve().parents[1]


def test_robust_demo_is_deterministic_and_respects_common_stop_set(capsys):
    path = ROOT / "examples" / "robust-demo.json"
    assert main([str(path), "--robust"]) == 0
    first = capsys.readouterr().out
    assert main([str(path), "--robust"]) == 0
    assert capsys.readouterr().out == first
    result = json.loads(first)
    assert result["mode"] == "robust_worst_case"
    assert result["combinations_evaluated"] == 7
    selected = set(result["selected_stations"])
    assert all(set(stop["station_id"] for stop in case["plan"]["stops"]) <= selected for case in result["case_plans"])
    outage = next(case for case in result["case_plans"] if case["name"] == "higher-energy-use-and-valley-outage")
    assert "valley-clean" not in {stop["station_id"] for stop in outage["plan"]["stops"]}
    assert result["worst_case_value"] == pytest.approx(max(case["plan"]["cost"] for case in result["case_plans"]))


@pytest.mark.parametrize("objective,field", [("cost", "cost"), ("carbon", "carbon_kg"), ("time", "elapsed_minutes")])
def test_one_case_matches_existing_optimizer_minimum(objective, field):
    data = json.loads((ROOT / "examples" / "robust-demo.json").read_text())
    data["stress_cases"] = data["stress_cases"][:1]
    route, vehicle, quantum, cases, _, _, _ = load_robust_scenario(data)
    result = robust_plan(route, vehicle, cases, energy_quantum_kwh=quantum, objective=objective, max_stops=len(route.stations), max_combinations=8)
    plans = plan_route(route, vehicle, energy_quantum_kwh=quantum)
    assert result is not None
    assert result.worst_case_value == pytest.approx(min(getattr(plan, field) for plan in plans))


def test_outage_can_make_all_shared_stop_sets_infeasible():
    data = json.loads((ROOT / "examples/robust-demo.json").read_text())
    data["base"]["route"]["stations"] = [data["base"]["route"]["stations"][0]]
    data["max_stops"] = 1
    data["stress_cases"] = [dict(data["stress_cases"][0], unavailable_station_ids=["ridge-fast"])]
    route, vehicle, quantum, cases, objective, max_stops, maximum = load_robust_scenario(data)
    assert robust_plan(route, vehicle, cases, energy_quantum_kwh=quantum, objective=objective, max_stops=max_stops, max_combinations=maximum) is None


@pytest.mark.parametrize("objective,field", [("cost", "cost"), ("carbon", "carbon_kg"), ("time", "elapsed_minutes")])
def test_robust_search_matches_independent_stop_subset_oracle(objective, field):
    """Check robust selection against explicit subset and scenario enumeration."""
    data = json.loads((ROOT / "examples/robust-demo.json").read_text())
    route, vehicle, quantum, cases, _, max_stops, _ = load_robust_scenario(data)
    metric = attrgetter(field)
    candidates = []
    for size in range(max_stops + 1):
        for chosen in itertools.combinations(route.stations, size):
            case_plans = []
            for case in cases:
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
                scenario_route = type(route)(route.distance_miles, route.drive_minutes, stations)
                scenario_vehicle = replace(
                    vehicle,
                    consumption_kwh_per_mile=vehicle.consumption_kwh_per_mile * case.consumption_multiplier,
                    reserve_kwh=vehicle.reserve_kwh if case.reserve_kwh is None else case.reserve_kwh,
                )
                plans = plan_route(scenario_route, scenario_vehicle, energy_quantum_kwh=quantum)
                if not plans:
                    break
                case_plans.append(min(plans, key=lambda plan: (metric(plan), plan.cost, plan.carbon_kg, plan.elapsed_minutes)))
            if len(case_plans) != len(cases):
                continue
            selected_ids = tuple(station.station_id for station in chosen)
            key = (
                max(metric(plan) for plan in case_plans),
                sum(plan.cost for plan in case_plans),
                sum(plan.carbon_kg for plan in case_plans),
                sum(plan.elapsed_minutes for plan in case_plans),
                selected_ids,
            )
            candidates.append((key, selected_ids, case_plans))

    expected_key, expected_ids, expected_plans = min(candidates, key=lambda row: row[0])
    actual = robust_plan(
        route, vehicle, cases, energy_quantum_kwh=quantum,
        objective=objective, max_stops=max_stops, max_combinations=8,
    )
    assert actual is not None
    assert actual.selected_stations == expected_ids
    assert actual.worst_case_value == pytest.approx(expected_key[0])
    assert [item.plan for item in actual.case_plans] == expected_plans


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda data: data.update(extra=True), "exactly"),
        (lambda data: data.update(objective="unknown"), "objective must"),
        (lambda data: data.update(max_combinations=1), "over max_combinations"),
        (lambda data: data["stress_cases"][0].update(unavailable_station_ids=["typo"]), "unknown stations"),
        (lambda data: data["stress_cases"][0].update(consumption_multiplier=True), "finite number"),
    ],
)
def test_robust_schema_rejects_bad_or_unsafe_inputs(mutate, message):
    data = json.loads((ROOT / "examples/robust-demo.json").read_text())
    mutate(data)
    with pytest.raises(ValueError, match=message):
        load_robust_scenario(data)


def test_base_scenario_still_loads_after_parser_refactor():
    route, _, _ = load_scenario(ROOT / "examples/demo.json")
    assert len(route.stations) == 3

