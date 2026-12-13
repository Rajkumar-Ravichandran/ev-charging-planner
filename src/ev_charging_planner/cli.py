"""Command line interface for offline scenario evaluation."""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys

from .core import plan_route
from .scenario import load_scenario


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Plan a fixed EV route from a local scenario file")
    parser.add_argument("scenario", type=Path, help="path to a self-contained scenario JSON")
    parser.add_argument("--output", type=Path, help="write JSON to this path (default: stdout)")
    args = parser.parse_args(argv)
    try:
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
        return 0 if plans else 2
    except (OSError, ValueError, RuntimeError, TypeError, KeyError) as exc:
        parser.exit(2, f"error: {exc}\n")
