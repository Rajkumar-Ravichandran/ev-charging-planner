import json
from pathlib import Path

import pytest

from ev_charging_planner.cli import main
from ev_charging_planner.scenario import load_scenario


ROOT = Path(__file__).resolve().parents[1]


def test_demo_scenario_cli_is_reproducible(capsys):
    scenario = ROOT / "examples" / "demo.json"
    assert main([str(scenario)]) == 0
    first = capsys.readouterr().out
    assert main([str(scenario)]) == 0
    second = capsys.readouterr().out
    assert first == second
    result = json.loads(first)
    assert result["status"] == "ok"
    assert result["plans"]


def test_cli_returns_nonzero_for_infeasible_input(tmp_path, capsys):
    source = json.loads((ROOT / "examples" / "demo.json").read_text())
    source["route"]["stations"] = []
    source["route"]["distance_miles"] = 400
    bad = tmp_path / "infeasible.json"
    bad.write_text(json.dumps(source))
    assert main([str(bad)]) == 2
    assert json.loads(capsys.readouterr().out)["status"] == "infeasible"


def test_scenario_rejects_unknown_fields_and_nonstandard_nan(tmp_path):
    source = json.loads((ROOT / "examples" / "demo.json").read_text())
    source["unexpected"] = True
    path = tmp_path / "unknown.json"
    path.write_text(json.dumps(source))
    with pytest.raises(ValueError, match="exactly"):
        load_scenario(path)
    path.write_text('{"route": NaN}')
    with pytest.raises(ValueError, match="non-standard"):
        load_scenario(path)


@pytest.mark.parametrize(
    ("path_parts", "value"),
    [
        (("energy_quantum_kwh",), True),
        (("route", "distance_miles"), False),
        (("vehicle", "capacity_kwh"), True),
        (("route", "stations", 0, "price_per_kwh"), True),
        (("vehicle", "charge_curve", 0, "max_power_kw"), False),
    ],
)
def test_scenario_rejects_boolean_values_for_numeric_fields(tmp_path, path_parts, value):
    source = json.loads((ROOT / "examples" / "demo.json").read_text())
    target = source
    for part in path_parts[:-1]:
        target = target[part]
    target[path_parts[-1]] = value
    path = tmp_path / "boolean-number.json"
    path.write_text(json.dumps(source))

    with pytest.raises(ValueError, match="JSON number"):
        load_scenario(path)
