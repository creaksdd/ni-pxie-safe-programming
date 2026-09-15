#!/usr/bin/env python3
"""Legacy 132-channel/384-step table checker. Use validate_program.py for v2 plans."""

from __future__ import annotations

import argparse
import csv
import math
import sys
from pathlib import Path
from typing import Any, Iterable


CHANNELS = [f"SMU{module}/{channel}" for module in range(5) for channel in range(24)] + [
    f"SMU5/{channel}" for channel in range(12)
]
EXPECTED_HEADER = ["state", "phase", *CHANNELS]
HEADER_ALIASES = {"状态": "state", "state": "state", "相位": "phase", "phase": "phase"}


def normalized_header(values: Iterable[Any]) -> list[str]:
    return ["" if value is None else str(value).strip() for value in values]


def canonical_header(values: Iterable[Any]) -> list[str]:
    return [HEADER_ALIASES.get(value.lower(), value) for value in normalized_header(values)]


def read_csv(path: Path) -> tuple[list[str], list[list[Any]]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        try:
            header = normalized_header(next(reader))
        except StopIteration as exc:
            raise ValueError("table is empty") from exc
        return header, [row for row in reader if any(str(cell).strip() for cell in row)]


def read_xlsx(path: Path) -> tuple[list[str], list[list[Any]]]:
    try:
        import openpyxl  # type: ignore
    except ImportError as exc:
        raise RuntimeError("openpyxl is required to validate .xlsx files") from exc
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        rows = workbook.active.iter_rows(values_only=True)
        try:
            header = normalized_header(next(rows))
        except StopIteration as exc:
            raise ValueError("workbook active sheet is empty") from exc
        data = [list(row) for row in rows if any(cell is not None and str(cell).strip() for cell in row)]
        return header, data
    finally:
        workbook.close()


def validate_table(header: list[str], rows: list[list[Any]], zero_tolerance: float) -> list[str]:
    errors: list[str] = []
    canonical = canonical_header(header)
    nonempty = [value for value in canonical if value]
    if len(nonempty) != len(set(nonempty)):
        errors.append("header contains duplicate names after alias normalization")
    missing = [name for name in EXPECTED_HEADER if name not in canonical]
    if missing:
        errors.append("missing required columns: " + ", ".join(missing[:20]))
        if len(missing) > 20:
            errors.append(f"additional missing columns omitted: {len(missing) - 20}")
        return errors
    column_index = {name: canonical.index(name) for name in EXPECTED_HEADER}
    highest_required_index = max(column_index.values())
    if len(rows) != 384:
        errors.append(f"data row count must be 384; got {len(rows)}")

    for index, row in enumerate(rows[:384]):
        excel_row = index + 2
        if len(row) <= highest_required_index:
            errors.append(f"row {excel_row}: required columns extend to index {highest_required_index + 1}; got {len(row)} cells")
            if len(errors) >= 100:
                break
            continue
        expected_state = f"t{index // 3}"
        expected_phase = index % 3 + 1
        state = str(row[column_index["state"]]).strip()
        try:
            raw_phase = row[column_index["phase"]]
            phase_number = float(raw_phase)
            phase = int(phase_number)
            if phase_number != phase:
                raise ValueError
        except (TypeError, ValueError):
            phase = -1
        if state != expected_state:
            errors.append(f"row {excel_row}: expected state {expected_state}, got {state!r}")
        if phase != expected_phase:
            errors.append(f"row {excel_row}: expected phase {expected_phase}, got {raw_phase!r}")

        for channel in CHANNELS:
            raw = row[column_index[channel]]
            try:
                value = float(raw)
            except (TypeError, ValueError):
                errors.append(f"row {excel_row} {channel}: value must be numeric, got {raw!r}")
                continue
            if not math.isfinite(value):
                errors.append(f"row {excel_row} {channel}: value must be finite, got {raw!r}")
            elif expected_phase in (1, 3) and abs(value) > zero_tolerance:
                errors.append(f"row {excel_row} {channel}: zero phase contains {value:g} V")
            if len(errors) >= 100:
                errors.append("additional row errors omitted")
                return errors
    return errors


def run_self_test() -> int:
    rows: list[list[Any]] = []
    for state in range(128):
        rows.append([f"t{state}", 1, *([0.0] * 132)])
        rows.append([f"t{state}", 2, *([1.0, -1.0] * 66)])
        rows.append([f"t{state}", 3, *([0.0] * 132)])
    if validate_table(EXPECTED_HEADER, rows, 1e-12):
        print("SELF-TEST FAIL: valid table was rejected")
        return 1
    rows[0][2] = 0.5
    if not validate_table(EXPECTED_HEADER, rows, 1e-12):
        print("SELF-TEST FAIL: invalid zero phase was accepted")
        return 1
    print("SELF-TEST PASS")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("table", nargs="?", type=Path, help=".xlsx or .csv voltage program")
    parser.add_argument("--zero-tolerance", type=float, default=1e-12)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        return run_self_test()
    if args.table is None:
        parser.error("table is required unless --self-test is used")
    if not math.isfinite(args.zero_tolerance) or args.zero_tolerance < 0:
        parser.error("--zero-tolerance must be a finite non-negative number")
    try:
        suffix = args.table.suffix.lower()
        if suffix == ".csv":
            header, rows = read_csv(args.table)
        elif suffix == ".xlsx":
            header, rows = read_xlsx(args.table)
        else:
            raise ValueError("supported file types are .xlsx and .csv")
        errors = validate_table(header, rows, args.zero_tolerance)
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 2
    if errors:
        print("PROGRAM FAIL")
        for error in errors:
            print(f"- {error}")
        return 1
    print("PROGRAM PASS")
    print(f"- file: {args.table.resolve()}")
    print("- states: t0..t127")
    print("- steps: 384")
    print("- voltages per step: 132 finite numeric values")
    print("- phases 1 and 3: zero")
    print("- hardware access: none")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
