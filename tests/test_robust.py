import json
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

