#!/usr/bin/env python3
"""Read-only static evidence scan for NI PXIe Python projects.

The report is a navigation aid, not a hardware-safety certification.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path


TEXT_SUFFIXES = {
    ".py", ".pyi", ".ps1", ".md", ".txt", ".toml", ".yaml", ".yml", ".json", ".ini", ".cfg", ".spec"
}
SKIP_PARTS = {".git", ".pytest_cache", ".mypy_cache", ".ruff_cache", "__pycache__", "build", "dist", ".venv", "venv"}
MAX_FILE_BYTES = 2_000_000


@dataclass(frozen=True)
class Check:
    name: str
    patterns: tuple[str, ...]
    guidance: str


CHECKS = (
    Check("NI-DCPower integration", (r"\bnidcpower\b", r"NI-?DCPower"), "Confirm supported driver/API version on target."),
    Check("configurable channel mapping", (r"channels", r"channel_map", r"inventory"), "Verify six complete 24-channel modules and configured subsets; do not infer correctness from counts."),
    Check("current limit configuration", (r"current_limit", r"current_level", r"current_range"), "Verify it occurs before output enable."),
    Check("safe initial/return voltage", (r"zero_before", r"zero_after", r"confirm.*zero", r"zero_tolerance"), "Review every normal and exceptional exit."),
    Check("output enable/disable", (r"output_enabled", r"output_enable"), "Trace all paths to false/disabled cleanup."),
    Check("commit/initiate lifecycle", (r"\.commit\s*\(", r"\.initiate\s*\(", r"initiate\s*\("), "Verify documented driver order and context cleanup."),
    Check("measure/fetch", (r"\.measure", r"\.fetch", r"measure_multiple", r"fetch_multiple"), "Check timeout, finite values, and timestamp source."),
    Check("Switch validation/connect", (r"validate_states", r"validate.*route", r"is_connected", r"disconnect_all", r"\bconnect\b"), "Require validation/readback before nonzero output."),
    Check("configurable routes", (r"routes", r"crosspoint", r"wires"), "Check physical endpoints, cross-module wires, and combined route conflicts."),
    Check("compliance handling", (r"compliance", r"in_compliance"), "Ensure compliance blocks further programming and enters cleanup."),
    Check("finally/cleanup", (r"\bfinally\s*:", r"safe_shutdown", r"cleanup"), "Preserve the primary error and aggregate cleanup failures."),
    Check("initialization delay", (r"initialization_delay", r"warm.?up", r"discard"), "Ensure discarded samples are excluded from formal records."),
    Check("simulation backend", (r"simulation", r"mock", r"fake.*backend"), "Keep simulation evidence separate from target acceptance."),
    Check("tests", (r"pytest", r"unittest", r"def test_"), "Run focused and full relevant suites."),
    Check("packaging", (r"PyInstaller", r"\.spec\b", r"portable"), "Smoke-test package with outputs disabled."),
)


def iter_text_files(root: Path):
    for path in root.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        if any(part in SKIP_PARTS for part in path.parts):
            continue
        try:
            if path.stat().st_size <= MAX_FILE_BYTES:
                yield path
        except OSError:
            continue


def read_text(path: Path) -> str:
    for encoding in ("utf-8", "utf-8-sig", "gb18030"):
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    return ""


def scan(root: Path) -> tuple[list[Path], dict[str, list[str]]]:
    files = list(iter_text_files(root))
    findings: dict[str, list[str]] = {check.name: [] for check in CHECKS}
    for path in files:
        text = read_text(path)
        if not text:
            continue
        relative = str(path.relative_to(root))
        for check in CHECKS:
            if any(re.search(pattern, text, re.IGNORECASE) for pattern in check.patterns):
                findings[check.name].append(relative)
    return files, findings


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--max-paths", type=int, default=5, help="maximum evidence paths printed per check")
    args = parser.parse_args()
    root = args.project.resolve()
    if not root.is_dir():
        print(f"FAIL: project directory not found: {root}", file=sys.stderr)
        return 2
    if args.max_paths < 1:
        parser.error("--max-paths must be positive")

    files, findings = scan(root)
    python_files = [path for path in files if path.suffix.lower() in {".py", ".pyi"}]
    if not python_files:
        print("FAIL: no Python source files found", file=sys.stderr)
        return 2

    print("NI PXIe STATIC AUDIT")
    print(f"- project: {root}")
    print(f"- text files scanned: {len(files)}")
    print(f"- Python files scanned: {len(python_files)}")
    print("- hardware access: none")
    print()
    for check in CHECKS:
        paths = findings[check.name]
        status = "FOUND" if paths else "MISSING/REVIEW"
        print(f"[{status}] {check.name}")
        if paths:
            for path in paths[: args.max_paths]:
                print(f"  - {path}")
            if len(paths) > args.max_paths:
                print(f"  - ... {len(paths) - args.max_paths} more")
        print(f"  review: {check.guidance}")

    missing = sum(not findings[check.name] for check in CHECKS)
    print()
    print(f"Summary: {len(CHECKS) - missing}/{len(CHECKS)} evidence categories found.")
    print("This lexical scan does not prove call order, safe hardware behavior, synchronization, or electrical correctness.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
