"""Command line interface for offline scenario evaluation."""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
import math
from pathlib import Path
import sys

from .core import plan_route
from .robust import load_robust_scenario, robust_plan
from .scenario import load_scenario


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Plan a fixed EV route from a local scenario file")
    parser.add_argument("scenario", type=Path, help="path to a self-contained scenario JSON")
    parser.add_argument("--robust", action="store_true", help="read a stress-case scenario and minimize its worst-case objective")
    parser.add_argument("--output", type=Path, help="write JSON to this path (default: stdout)")
    args = parser.parse_args(argv)
    try:
        if args.robust:
            with args.scenario.open(encoding="utf-8") as stream:
                data = json.load(stream, parse_constant=_reject_json_constant)
            route, vehicle, quantum, cases, objective, max_stops, max_combinations = load_robust_scenario(data)
            result = robust_plan(route, vehicle, cases, energy_quantum_kwh=quantum, objective=objective, max_stops=max_stops, max_combinations=max_combinations)
            payload = {
                "status": "ok" if result else "infeasible",
                "mode": "robust_worst_case",
                "energy_quantum_kwh": quantum,
                "objective": objective,
                "worst_case_value": result.worst_case_value if result else None,
                "selected_stations": list(result.selected_stations) if result else [],
                "combinations_evaluated": result.combinations_evaluated if result else sum(math.comb(len(route.stations), size) for size in range(max_stops + 1)),
                "case_plans": [asdict(item) for item in result.case_plans] if result else [],
            }
        else:
            route, vehicle, quantum = load_scenario(args.scenario)
            plans = plan_route(route, vehicle, energy_quantum_kwh=quantum)
            payload = {
                "status": "ok" if plans else "infeasible",
                "energy_quantum_kwh": quantum,
                "objectives": ["charging_cost", "estimated_grid_co2e_kg", "drive_plus_charge_minutes"],
                "plans": [asdict(plan) for plan in plans],
            }
        rendered = json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n"
        if args.output:
            args.output.write_text(rendered, encoding="utf-8")
        else:
            sys.stdout.write(rendered)
        return 0 if payload["status"] == "ok" else 2
    except (OSError, ValueError, RuntimeError, TypeError, KeyError) as exc:
        parser.exit(2, f"error: {exc}\n")


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"non-standard JSON numeric constant {value!r} is not allowed")
