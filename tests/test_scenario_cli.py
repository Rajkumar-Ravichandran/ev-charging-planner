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


def test_scenario_rejects_boolean_numeric_values(tmp_path):
    source = json.loads((ROOT / "examples" / "demo.json").read_text())
    source["vehicle"]["capacity_kwh"] = True
    path = tmp_path / "boolean-number.json"
    path.write_text(json.dumps(source))

    with pytest.raises(ValueError, match="capacity_kwh must be a finite number"):
        load_scenario(path)


def test_scenario_rejects_non_string_station_id_as_input_error(tmp_path):
    source = json.loads((ROOT / "examples" / "demo.json").read_text())
    source["route"]["stations"][0]["station_id"] = 42
    path = tmp_path / "invalid-station-id.json"
    path.write_text(json.dumps(source))

    with pytest.raises(ValueError, match="station_id cannot be empty"):
        load_scenario(path)


@pytest.mark.parametrize(
    ("section", "field", "value", "message"),
    [
        ("route", "stations", None, "route.stations must be an array"),
        ("vehicle", "charge_curve", {}, "vehicle.charge_curve must be an array"),
    ],
)
def test_scenario_rejects_non_array_collections(tmp_path, section, field, value, message):
    source = json.loads((ROOT / "examples" / "demo.json").read_text())
    source[section][field] = value
    path = tmp_path / "invalid-array.json"
    path.write_text(json.dumps(source))

    with pytest.raises(ValueError, match=message):
        load_scenario(path)
