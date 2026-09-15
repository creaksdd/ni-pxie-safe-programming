#!/usr/bin/env python3
"""Legacy 128/132 profile checker. Use validate_program.py for v2 144-channel plans."""

from __future__ import annotations

import argparse
import json
import math
import sys
from copy import deepcopy
from pathlib import Path
from typing import Any


EXPECTED_ACQUISITION = {
    "SMU0": 24,
    "SMU1": 24,
    "SMU2": 24,
    "SMU3": 24,
    "SMU4": 24,
    "SMU5": 8,
}
EXPECTED_PROGRAMMING = {**EXPECTED_ACQUISITION, "SMU5": 12}
EXPECTED_ROWS = {
    "switch10_r1": "SMU5/8",
    "switch10_r0": "SMU5/9",
    "switch14_r1": "SMU5/10",
    "switch14_r0": "SMU5/11",
}
EXPECTED_R1_ZERO = ["SMU5/8", "SMU5/10"]


def expand_channels(modules: dict[str, int]) -> list[str]:
    return [f"{module}/{channel}" for module, count in modules.items() for channel in range(count)]


def validate_profile(data: dict[str, Any]) -> list[str]:
    errors: list[str] = []

    def expect(label: str, actual: Any, expected: Any) -> None:
        if actual != expected:
            errors.append(f"{label}: expected {expected!r}, got {actual!r}")

    expect("acquisition_modules", data.get("acquisition_modules"), EXPECTED_ACQUISITION)
    expect("programming_modules", data.get("programming_modules"), EXPECTED_PROGRAMMING)
    expect("row_channels", data.get("row_channels"), EXPECTED_ROWS)
    expect("r1_zero_channels", data.get("r1_zero_channels"), EXPECTED_R1_ZERO)
    expect("column_state_prefix", data.get("column_state_prefix"), "t")
    expect("column_state_first", data.get("column_state_first"), 0)
    expect("column_state_last", data.get("column_state_last"), 127)
    expect("activation_state", data.get("activation_state"), "t999")

    switch_name = data.get("switch_virtual_device")
    if not isinstance(switch_name, str) or not switch_name.strip():
        errors.append("switch_virtual_device must be a non-empty string")

    acquisition = expand_channels(data.get("acquisition_modules", {}))
    programming = expand_channels(data.get("programming_modules", {}))
    if len(acquisition) != 128 or len(set(acquisition)) != 128:
        errors.append(f"expanded acquisition map must contain 128 unique channels; got {len(acquisition)}")
    if len(programming) != 132 or len(set(programming)) != 132:
        errors.append(f"expanded programming map must contain 132 unique channels; got {len(programming)}")
    if programming[:128] != acquisition:
        errors.append("the first 128 programming channels must exactly match acquisition channels")
    if programming[128:] != ["SMU5/8", "SMU5/9", "SMU5/10", "SMU5/11"]:
        errors.append("programming row-channel order is invalid")

    defaults = data.get("defaults")
    required_defaults = {
        "column_current_limit_a",
        "row_current_limit_a",
        "zero_tolerance_v",
        "zero_timeout_s",
        "zero_confirm_count",
        "initialization_delay_s",
    }
    if not isinstance(defaults, dict):
        errors.append("defaults must be an object")
    else:
        missing = sorted(required_defaults - defaults.keys())
        if missing:
            errors.append(f"defaults missing: {', '.join(missing)}")
        for key in required_defaults - {"zero_confirm_count"}:
            value = defaults.get(key)
            if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
                errors.append(f"defaults.{key} must be finite numeric")
            elif value < 0:
                errors.append(f"defaults.{key} must be non-negative")
        count = defaults.get("zero_confirm_count")
        if not isinstance(count, int) or isinstance(count, bool) or count < 1:
            errors.append("defaults.zero_confirm_count must be a positive integer")

    return errors


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("profile root must be a JSON object")
    return data


def run_self_test() -> int:
    valid = {
        "switch_virtual_device": "Switch1014-2",
        "column_state_prefix": "t",
        "column_state_first": 0,
        "column_state_last": 127,
        "activation_state": "t999",
        "acquisition_modules": EXPECTED_ACQUISITION,
        "programming_modules": EXPECTED_PROGRAMMING,
        "row_channels": EXPECTED_ROWS,
        "r1_zero_channels": EXPECTED_R1_ZERO,
        "defaults": {
            "column_current_limit_a": 1e-5,
            "row_current_limit_a": 1e-3,
            "zero_tolerance_v": 0.05,
            "zero_timeout_s": 2.0,
            "zero_confirm_count": 2,
            "initialization_delay_s": 2.0,
        },
    }
    if validate_profile(valid):
        print("SELF-TEST FAIL: valid profile was rejected")
        return 1
    invalid = deepcopy(valid)
    invalid["acquisition_modules"]["SMU5"] = 9
    if not validate_profile(invalid):
        print("SELF-TEST FAIL: invalid profile was accepted")
        return 1
    print("SELF-TEST PASS")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", nargs="?", type=Path, help="profile JSON to validate")
    parser.add_argument("--self-test", action="store_true", help="run in-memory positive and negative tests")
    args = parser.parse_args()
    if args.self_test:
        return run_self_test()
    if args.profile is None:
        parser.error("profile is required unless --self-test is used")
    try:
        data = load_json(args.profile)
        errors = validate_profile(data)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 2
    if errors:
        print("PROFILE FAIL")
        for error in errors:
            print(f"- {error}")
        return 1
    acquisition = expand_channels(data["acquisition_modules"])
    programming = expand_channels(data["programming_modules"])
    print("PROFILE PASS")
    print(f"- name: {data.get('profile_name', '<unnamed>')}")
    print(f"- switch: {data['switch_virtual_device']}")
    print(f"- acquisition channels: {len(acquisition)} ({acquisition[0]} .. {acquisition[-1]})")
    print(f"- programming channels: {len(programming)} ({programming[0]} .. {programming[-1]})")
    print("- states: t0..t127; activation: t999")
    print("- hardware access: none")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
