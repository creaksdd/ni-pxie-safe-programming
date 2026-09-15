"""Offline regression tests of mappings, route networks and abstract sequencing."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from validate_program import InvalidPlan, load_plan, trace, validate


def fixture():
    return {
        "schema_version": 2,
        "smus": [{"id": f"SMU{i}", "model": "PXIe-4163", "channels": 24} for i in range(6)],
        "switches": [], "terminals": [], "wires": [], "routes": {},
        "channels": {"SMU5/23": {"mode": "voltage", "limit_v": 1, "limit_a": 1e-5}},
        "repeat": 1, "settle_s": 0.05,
        "steps": [{"id": "measure", "routes": [], "values": {"SMU5/23": 0.1}, "hold_s": 1}],
    }


def add_switch(plan, identifier):
    plan["switches"].append({"id": identifier, "model": "PXI-2533", "topology": "1-wire 4x64"})


class ValidationTests(unittest.TestCase):
    def test_all_144_channels_and_numeric_order(self):
        p = fixture()
        order = [f"SMU{i}/{ch}" for i in range(6) for ch in range(24)]
        p["channels"] = {ch: {"mode": "voltage", "limit_v": 1, "limit_a": 1e-5} for ch in reversed(order)}
        p["steps"][0]["values"] = {ch: i / 1000 for i, ch in enumerate(order)}
        checked = validate(p)
        self.assertEqual(checked["ordered_channels"], order)
        self.assertEqual([order[i] for i in (0, 23, 24, 119, 120, 143)],
                         ["SMU0/0", "SMU0/23", "SMU1/0", "SMU4/23", "SMU5/0", "SMU5/23"])
        applied = next(e for e in trace(p)["events"] if e["op"] == "apply")
        self.assertEqual(applied["values"][-1], ["SMU5/23", 0.143])

    def test_arbitrary_aliases(self):
        p = fixture()
        p["smus"][5]["id"] = "PXI1Slot8"
        p["channels"]["PXI1Slot8/23"] = p["channels"].pop("SMU5/23")
        p["steps"][0]["values"] = {"PXI1Slot8/23": 0.2}
        self.assertEqual(validate(p)["ordered_channels"], ["PXI1Slot8/23"])

    def test_module_counts_and_duplicate_resources(self):
        for mutation in (lambda p: p["smus"].pop(),
                         lambda p: p["smus"][5].update(channels=12),
                         lambda p: p["smus"][5].update(id="smu0"),
                         lambda p: add_switch(p, "SMU0")):
            p = fixture()
            mutation(p)
            with self.assertRaises(InvalidPlan):
                validate(p)

    def test_out_of_range_smu(self):
        p = fixture()
        p["channels"]["SMU5/24"] = p["channels"].pop("SMU5/23")
        with self.assertRaisesRegex(InvalidPlan, "unknown SMU"):
            validate(p)

    def test_seven_matrices_boundary_ports(self):
        p = fixture()
        for i in range(7):
            add_switch(p, f"M{i}")
            p["routes"][f"custom_{i}"] = [[f"M{i}/r3", f"M{i}/c63"]]
        p["steps"][0]["routes"] = list(p["routes"])
        self.assertEqual(len(validate(p)["targets"][0]), 7)

    def test_reserved_namespace(self):
        for reserved in ("DUT", "REF", "dut"):
            p = fixture()
            p["smus"][5]["id"] = reserved
            with self.assertRaisesRegex(InvalidPlan, "reserved"):
                validate(p)

    def test_bad_matrix_endpoints(self):
        for endpoint in ("M/r4", "M/c64", "Other/c0"):
            p = fixture()
            add_switch(p, "M")
            p["routes"] = {"bad": [["M/r0", endpoint]]}
            with self.assertRaises(InvalidPlan):
                validate(p)

    def test_crosspoint_is_same_matrix_row_to_column(self):
        for endpoint in ("B/c0", "A/r1"):
            p = fixture()
            add_switch(p, "A")
            add_switch(p, "B")
            p["routes"] = {"bad": [["A/r0", endpoint]]}
            with self.assertRaisesRegex(InvalidPlan, "same matrix"):
                validate(p)

    def test_cross_module_short_only_when_routes_combined(self):
        p = fixture()
        add_switch(p, "A")
        add_switch(p, "B")
        p["wires"] = [["SMU0/0", "A/r0"], ["A/c0", "B/c1"], ["B/r1", "SMU5/23"]]
        p["routes"] = {"left": [["A/r0", "A/c0"]], "right": [["B/r1", "B/c1"]]}
        for selected in (["left"], ["right"]):
            p["steps"][0]["routes"] = selected
            validate(p)
        p["steps"][0]["routes"] = ["left", "right"]
        with self.assertRaisesRegex(InvalidPlan, "output short"):
            validate(p)

    def test_one_row_many_columns_is_valid(self):
        p = fixture()
        add_switch(p, "A")
        p["wires"] = [["SMU5/23", "A/r0"]]
        p["routes"] = {"all": [["A/r0", f"A/c{i}"] for i in range(64)]}
        p["steps"][0]["routes"] = ["all"]
        self.assertEqual(len(validate(p)["targets"][0]), 64)

    def test_ground_short_and_permanent_source_short(self):
        for endpoint in ("REF/GND", "SMU1/0"):
            p = fixture()
            p["terminals"] = ["REF/GND"]
            p["wires"] = [["SMU5/23", endpoint]]
            with self.assertRaises(InvalidPlan):
                validate(p)

    def test_unknown_wire_and_reverse_duplicate(self):
        for wires in ([["SMU5/23", "DUT/not_declared"]],
                      [["SMU5/23", "DUT/a"], ["DUT/a", "SMU5/23"]]):
            p = fixture()
            p["terminals"] = ["DUT/a"]
            p["wires"] = wires
            with self.assertRaises(InvalidPlan):
                validate(p)

    def test_duplicate_route_and_overlapping_crosspoints(self):
        p = fixture()
        add_switch(p, "A")
        p["routes"] = {"a": [["A/r0", "A/c0"]], "b": [["A/c0", "A/r0"]]}
        for selected in (["a", "a"], ["a", "b"], ["missing"]):
            p["steps"][0]["routes"] = selected
            with self.assertRaises(InvalidPlan):
                validate(p)

    def test_finite_numeric_values_only(self):
        for bad in (True, None, "0.1", float("nan"), float("inf"), 10 ** 1000):
            p = fixture()
            p["steps"][0]["values"]["SMU5/23"] = bad
            with self.assertRaises(InvalidPlan):
                validate(p)

    def test_voltage_and_current_source_limits(self):
        p = fixture()
        p["steps"][0]["values"]["SMU5/23"] = 1.01
        with self.assertRaisesRegex(InvalidPlan, "limit_v"):
            validate(p)
        p["channels"]["SMU5/23"]["mode"] = "current"
        p["steps"][0]["values"]["SMU5/23"] = -1e-5
        validate(p)
        p["steps"][0]["values"]["SMU5/23"] = -1.01e-5
        with self.assertRaisesRegex(InvalidPlan, "limit_a"):
            validate(p)

    def test_limit_configuration(self):
        for key, bad in (("limit_a", 0), ("limit_v", -1), ("limit_a", 0.051),
                         ("limit_v", 25), ("limit_v", float("inf")), ("mode", "pulse")):
            p = fixture()
            p["channels"]["SMU5/23"][key] = bad
            with self.assertRaises(InvalidPlan):
                validate(p)

    def test_missing_and_extra_values(self):
        for values in ({}, {"SMU5/23": 0.1, "SMU0/0": 0}):
            p = fixture()
            p["steps"][0]["values"] = values
            with self.assertRaises(InvalidPlan):
                validate(p)

    def test_invalid_duration_repeat_and_structure(self):
        for key, bad in (("repeat", 0), ("repeat", True), ("repeat", 1.2),
                         ("settle_s", -1), ("steps", []), ("channels", [])):
            p = fixture()
            p[key] = bad
            with self.assertRaises(InvalidPlan):
                validate(p)
        p = fixture()
        p["steps"][0]["hold_s"] = -0.01
        with self.assertRaises(InvalidPlan):
            validate(p)
        p = fixture()
        p["steps"].append(copy.deepcopy(p["steps"][0]))
        with self.assertRaisesRegex(InvalidPlan, "duplicate step"):
            validate(p)

    def test_unknown_fields_rejected(self):
        p = fixture()
        p["steps"][0]["holds"] = 4
        with self.assertRaisesRegex(InvalidPlan, "unknown"):
            validate(p)

    def test_json_duplicate_keys_and_nonfinite_literals(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "input.json"
            for raw in ('{"a":1,"a":2}', '{"v":NaN}', '{"v":Infinity}'):
                path.write_text(raw, encoding="utf-8")
                with self.assertRaises(InvalidPlan):
                    load_plan(path)
            path.write_text(json.dumps(fixture()), encoding="utf-8-sig")
            validate(load_plan(path))

    def test_trace_readback_before_apply_and_break_before_make(self):
        p = fixture()
        add_switch(p, "A")
        p["routes"] = {"one": [["A/r0", "A/c0"]], "two": [["A/r0", "A/c1"]]}
        p["steps"][0]["routes"] = ["one"]
        for i, route in enumerate(("one", "two")):
            step = copy.deepcopy(p["steps"][0])
            step.update(id=f"later{i}", routes=[route])
            p["steps"].append(step)
        operations = [event["op"] for event in trace(p)["events"]]
        self.assertEqual(operations.count("connect"), 2)
        self.assertEqual(operations.count("verify_routes"), 3)
        for i, op in enumerate(operations):
            if op == "connect":
                self.assertEqual(operations[i - 2:i], ["quiesce", "disconnect_owned"])
            if op == "apply":
                self.assertEqual(operations[i - 1], "verify_routes")
        self.assertEqual(operations[-1], "cleanup")
        self.assertEqual(trace(p)["on_error"], "cleanup")

    def test_route_only_never_configures_or_applies_smu(self):
        p = fixture()
        add_switch(p, "A")
        p["channels"] = {}
        p["steps"][0]["values"] = {}
        p["routes"] = {"select": [["A/r0", "A/c2"]]}
        p["steps"][0]["routes"] = ["select"]
        operations = [e["op"] for e in trace(p)["events"]]
        self.assertIn("connect", operations)
        self.assertNotIn("configure_disabled", operations)
        self.assertNotIn("apply", operations)
        self.assertNotIn("quiesce", operations)

    def test_direct_smu_no_switch_requirement(self):
        p = fixture()
        p["repeat"] = 1000000
        result = trace(p)
        self.assertNotIn("connect", [event["op"] for event in result["events"]])
        self.assertEqual(result["events"][1], {"op": "begin_repeat", "count": 1000000})
        self.assertLess(len(result["events"]), 10)

    def test_example(self):
        path = Path(__file__).resolve().parents[1] / "references" / "program-example.json"
        checked = validate(load_plan(path))
        self.assertEqual(len(checked["inventory"]), 144)
        self.assertEqual(checked["ordered_channels"], ["SMU0/0", "SMU5/23"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
