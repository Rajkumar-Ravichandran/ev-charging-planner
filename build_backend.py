"""Minimal dependency-free PEP 517 wheel builder for this pure-Python package."""

from __future__ import annotations

import base64
import csv
import hashlib
from io import StringIO
from pathlib import Path
import zipfile


NAME = "ev_charging_planner"
VERSION = "0.1.0"
DIST_INFO = f"{NAME}-{VERSION}.dist-info"


def get_requires_for_build_wheel(config_settings=None):
    return []


def build_wheel(wheel_directory, config_settings=None, metadata_directory=None):
    root = Path(__file__).parent
    output = Path(wheel_directory)
    output.mkdir(parents=True, exist_ok=True)
    wheel_name = f"{NAME}-{VERSION}-py3-none-any.whl"
    wheel_path = output / wheel_name
    files = {
        path.relative_to(root / "src").as_posix(): path.read_bytes()
        for path in sorted((root / "src" / "ev_charging_planner").rglob("*.py"))
    }
    files[f"{DIST_INFO}/METADATA"] = (
        "Metadata-Version: 2.1\n"
        f"Name: {NAME.replace('_', '-')}\n"
        f"Version: {VERSION}\n"
        "Requires-Python: >=3.12\n"
        "Provides-Extra: test\n"
        "Requires-Dist: pytest<10,>=8; extra == 'test'\n\n"
        "Offline EV corridor charging planner with cost, carbon, and time Pareto tradeoffs.\n"
    ).encode()
    files[f"{DIST_INFO}/WHEEL"] = b"Wheel-Version: 1.0\nGenerator: ev-charging-planner\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
    files[f"{DIST_INFO}/entry_points.txt"] = b"[console_scripts]\nev-charge-plan = ev_charging_planner.cli:main\n"
    records = []
    for name, content in files.items():
        digest = base64.urlsafe_b64encode(hashlib.sha256(content).digest()).rstrip(b"=").decode()
        records.append((name, f"sha256={digest}", str(len(content))))
    record_name = f"{DIST_INFO}/RECORD"
    records.append((record_name, "", ""))
    buffer = StringIO()
    csv.writer(buffer, lineterminator="\n").writerows(records)
    files[record_name] = buffer.getvalue().encode()
    with zipfile.ZipFile(wheel_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return wheel_name
