#!/usr/bin/env python3
"""Validate v2 NI plans and emit an abstract trace; never access hardware."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from pathlib import Path


class InvalidPlan(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise InvalidPlan(message)


def fields(value, required, where):
    require(isinstance(value, dict), f"{where}: expected object")
    require(set(value) == set(required),
            f"{where}: missing={sorted(set(required) - set(value))}; "
            f"unknown={sorted(set(value) - set(required))}")


def array(value, where):
    require(isinstance(value, list), f"{where}: expected array")
    return value


def number(value, where, positive=False):
    require(type(value) in (int, float), f"{where}: expected number, not bool/string/null")
    try:
        finite = math.isfinite(value)
    except OverflowError:
        finite = False
    require(finite, f"{where}: must be finite")
    if positive:
        require(value > 0, f"{where}: must be positive")
    return value


def duration(value, where):
    require(number(value, where) >= 0, f"{where}: must be non-negative")


def name(value, where):
    require(isinstance(value, str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]*", value),
            f"{where}: use a nonempty device/route identifier without slash or whitespace")
    return value


def no_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"JSON duplicate key: {key}")
        result[key] = value
    return result


def reject_constant(token):
    raise InvalidPlan(f"JSON non-finite literal: {token}")


def load_plan(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"),
                      object_pairs_hook=no_duplicate_keys, parse_constant=reject_constant)


def network_check(edges, all_channels, where):
    """Union all hardwires and crosspoints, including paths between modules."""
    parents = {}

    def root(node):
        parents.setdefault(node, node)
        while parents[node] != node:
            parents[node] = parents[parents[node]]
            node = parents[node]
        return node

    for a, b in edges:
        parents[root(a)] = root(b)
    groups = {}
    for channel in all_channels:
        if channel in parents:
            groups.setdefault(root(channel), []).append(channel)
    ground = root("REF/GND") if "REF/GND" in parents else None
    for connected, sources in groups.items():
        require(len(sources) <= 1,
                f"{where}: SMU output short through wires/routes: {', '.join(sources)}")
        require(connected != ground, f"{where}: output directly wired to REF/GND: {sources[0]}")


def validate(plan):
    fields(plan, {"schema_version", "smus", "switches", "terminals", "wires",
                  "routes", "channels", "repeat", "settle_s", "steps"}, "plan")
    require(type(plan["schema_version"]) is int and plan["schema_version"] == 2,
            "schema_version must be integer 2")
    smus = array(plan["smus"], "smus")
    require(len(smus) == 6, "smus: require six modules, each with 24 channels")
    identifiers = set()
    inventory = []
    for i, smu in enumerate(smus):
        where = f"smus[{i}]"
        fields(smu, {"id", "model", "channels"}, where)
        device = name(smu["id"], where + ".id")
        require(device.casefold() not in {"dut", "ref"}, f"reserved terminal namespace: {device}")
        require(device.casefold() not in identifiers, f"duplicate resource: {device}")
        identifiers.add(device.casefold())
        require(smu["model"] == "PXIe-4163", f"{where}: expected PXIe-4163")
        require(type(smu["channels"]) is int and smu["channels"] == 24,
                f"{where}: must expose all 24 physical channels")
        inventory.extend(f"{device}/{ch}" for ch in range(24))

    switches = array(plan["switches"], "switches")
    switch_ports = {}
    for i, switch in enumerate(switches):
        where = f"switches[{i}]"
        fields(switch, {"id", "model", "topology"}, where)
        device = name(switch["id"], where + ".id")
        require(device.casefold() not in {"dut", "ref"}, f"reserved terminal namespace: {device}")
        require(device.casefold() not in identifiers, f"duplicate resource: {device}")
        identifiers.add(device.casefold())
        require(switch["model"] == "PXI-2533", f"{where}: expected PXI-2533")
        require(switch["topology"] == "1-wire 4x64", f"{where}: expected 1-wire 4x64")
        for kind, count in (("r", 4), ("c", 64)):
            for port in range(count):
                switch_ports[f"{device}/{kind}{port}"] = (device, kind)

    terminals = array(plan["terminals"], "terminals")
    seen = set()
    for terminal in terminals:
        require(isinstance(terminal, str) and
                (terminal == "REF/GND" or re.fullmatch(r"DUT/[A-Za-z0-9_.-]+", terminal)),
                f"invalid external terminal: {terminal!r}")
        require(terminal not in seen, f"duplicate terminal: {terminal}")
        seen.add(terminal)
    nodes = set(inventory) | set(switch_ports) | seen

    def edges(raw, where, crosspoints=False):
        result = []
        seen_edges = set()
        for i, pair in enumerate(array(raw, where)):
            require(isinstance(pair, list) and len(pair) == 2,
                    f"{where}[{i}]: expected two endpoints")
            a, b = pair
            require(isinstance(a, str) and isinstance(b, str), f"{where}[{i}]: endpoints must be strings")
            require(a in nodes and b in nodes, f"{where}[{i}]: unknown endpoint {a!r} or {b!r}")
            require(a != b, f"{where}[{i}]: self-connection")
            if crosspoints:
                require(a in switch_ports and b in switch_ports, f"{where}[{i}]: expected switch ports")
                module_a, kind_a = switch_ports[a]
                module_b, kind_b = switch_ports[b]
                require(module_a == module_b and {kind_a, kind_b} == {"r", "c"},
                        f"{where}[{i}]: crosspoint must be one row and column on the same matrix")
            pair = tuple(sorted((a, b)))
            require(pair not in seen_edges, f"{where}: duplicate edge {pair}")
            seen_edges.add(pair)
            result.append(pair)
        return result

    wires = edges(plan["wires"], "wires")
    network_check(wires, inventory, "permanent wiring")
    routes = plan["routes"]
    require(isinstance(routes, dict), "routes: expected object")
    physical_routes = {}
    for route, raw in routes.items():
        name(route, "route name")
        physical_routes[route] = edges(raw, f"route {route}", crosspoints=True)

    channels = plan["channels"]
    require(isinstance(channels, dict), "channels: expected object")
    for channel, config in channels.items():
        require(channel in inventory, f"unknown SMU channel: {channel}")
        fields(config, {"mode", "limit_v", "limit_a"}, channel)
        require(config["mode"] in ("voltage", "current"), f"{channel}: unsupported source mode")
        require(number(config["limit_v"], channel + ".limit_v", positive=True) <= 24,
                f"{channel}: limit_v exceeds 24 V")
        require(number(config["limit_a"], channel + ".limit_a", positive=True) <= 0.05,
                f"{channel}: limit_a exceeds 0.05 A")

    require(type(plan["repeat"]) is int and plan["repeat"] > 0, "repeat: expected positive integer")
    duration(plan["settle_s"], "settle_s")
    steps = array(plan["steps"], "steps")
    require(bool(steps), "steps: require at least one step")
    step_ids = set()
    targets = []
    for i, step in enumerate(steps):
        where = f"steps[{i}]"
        fields(step, {"id", "routes", "values", "hold_s"}, where)
        identifier = name(step["id"], where + ".id")
        require(identifier not in step_ids, f"duplicate step id: {identifier}")
        step_ids.add(identifier)
        duration(step["hold_s"], where + ".hold_s")
        selected = array(step["routes"], where + ".routes")
        used_routes = set()
        combined = []
        for route in selected:
            require(isinstance(route, str) and route in routes, f"{where}: unknown route {route!r}")
            require(route not in used_routes, f"{where}: duplicate route {route}")
            used_routes.add(route)
            combined.extend(physical_routes[route])
        require(len(set(combined)) == len(combined), f"{where}: overlapping routes repeat a crosspoint")
        network_check(wires + combined, inventory, where)
        fields(step["values"], channels, where + ".values")
        for channel, raw in step["values"].items():
            value = number(raw, where + "." + channel)
            config = channels[channel]
            limit_key = "limit_v" if config["mode"] == "voltage" else "limit_a"
            require(abs(value) <= config[limit_key], f"{where}: {channel} exceeds {limit_key}")
        targets.append(sorted(combined))

    ordered = [channel for channel in inventory if channel in channels]
    return {"inventory": inventory, "ordered_channels": ordered, "targets": targets}


def trace(plan):
    checked = validate(plan)
    events = []
    if checked["ordered_channels"]:
        events.append({"op": "configure_disabled", "channels": checked["ordered_channels"],
                       "config": plan["channels"]})
    events.append({"op": "begin_repeat", "count": plan["repeat"]})
    previous = None
    for step, target in zip(plan["steps"], checked["targets"]):
        if plan["switches"] and target != previous:
            if checked["ordered_channels"]:
                events.append({"op": "quiesce", "channels": checked["ordered_channels"]})
            events.append({"op": "disconnect_owned", "switches": [s["id"] for s in plan["switches"]]})
            if target:
                events.append({"op": "connect", "crosspoints": target})
            events.append({"op": "wait_settle", "seconds": plan["settle_s"]})
        if plan["switches"]:
            events.append({"op": "verify_routes", "crosspoints": target, "reject_extras": True})
        if checked["ordered_channels"]:
            events.append({"op": "apply", "step": step["id"],
                           "values": [[ch, step["values"][ch]] for ch in checked["ordered_channels"]]})
        events.append({"op": "hold_measure" if checked["ordered_channels"] else "hold",
                       "step": step["id"], "seconds": step["hold_s"]})
        previous = target
    events.extend([{"op": "end_repeat"}, {"op": "cleanup"}])
    return {"on_error": "cleanup", "events": events}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--trace", action="store_true", help="print abstract loop/body actions, not NI API calls")
    args = parser.parse_args()
    try:
        plan = load_plan(args.plan)
        result = validate(plan)
        digest = hashlib.sha256(json.dumps(plan, sort_keys=True, allow_nan=False).encode("utf-8")).hexdigest()
        output = {"status": "PASS (offline conditions only)", "hardware_access": False,
                  "plan_sha256": digest, "inventory_count": len(result["inventory"]),
                  "selected_channels": result["ordered_channels"], "switch_count": len(plan["switches"]),
                  "step_count": len(plan["steps"]), "repeat": plan["repeat"]}
        if args.trace:
            output["trace"] = trace(plan)
        print(json.dumps(output, ensure_ascii=False, indent=2))
        return 0
    except (OSError, UnicodeError, ValueError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
