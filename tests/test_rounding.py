"""Tests for rounding the values that are stored in Domoticz.

Run from the repository root: python3 -m unittest discover -s tests

Power values are an average of several samples, so Domoticz showed values such
as "5.77348 Watt" on the Power and Total Energy devices. Power (W, VA, VAr) and
energy counters (Wh) are now stored as whole numbers, using the real device
tables of the plugin.
"""

import importlib.util
import os
import sys
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, filename))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _load_modules():
    """Load the real tables and plugin, then put sys.modules back as it was."""
    names = ("Domoticz", "solaredge_modbus", "helpers", "inverters", "meters", "batteries")
    saved = {name: sys.modules.get(name) for name in names}
    try:
        domoticz = types.ModuleType("Domoticz")
        domoticz.Log = lambda message: None
        domoticz.Debugging = lambda level: None
        sys.modules["Domoticz"] = domoticz
        se = types.ModuleType("solaredge_modbus")
        se.INVERTER_STATUS_MAP = ["Undefined", "Off", "Sleeping", "Grid Monitoring", "Producing"]
        se.BATTERY_STATUS_MAP = ["Undefined", "Off"]
        sys.modules["solaredge_modbus"] = se
        _load("helpers", "helpers.py")
        tables = {
            "inverters": _load("inverters", "inverters.py"),
            "meters": _load("meters", "meters.py"),
            "batteries": _load("batteries", "batteries.py"),
        }
        plugin = _load("se_plugin_rounding", "plugin.py")
        return plugin, tables
    finally:
        for name, module in saved.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module


plugin, TABLES = _load_modules()
inverters = TABLES["inverters"]


class FakeDevice:
    def __init__(self, sValue=""):
        self.sValue = sValue
        self.nValue = 0
        self.updates = []

    def Update(self, nValue, sValue, TimedOut=0):
        self.updates.append(sValue)
        self.sValue = sValue


def _row(table, unit):
    return next(row for row in table if row[plugin.Column.ID] == unit)


class RoundingTest(unittest.TestCase):
    def setUp(self):
        self.table = inverters.SINGLE_PHASE_INVERTER
        for row in self.table:
            if row[plugin.Column.MATH]:
                row[plugin.Column.MATH].samples = []
        self.devices = {row[plugin.Column.ID]: FakeDevice() for row in self.table}
        self.devices[inverters.InverterUnit.ENERGY_TOTAL] = FakeDevice("5;1846000")
        plugin.Devices = self.devices
        self.p = plugin.BasePlugin()
        self.p.do_math = True

    def _process(self, samples, energy_total=1848000, energy_total_scale=0):
        data = {
            "power_ac": 0, "power_ac_scale": 0,
            "energy_total": energy_total, "energy_total_scale": energy_total_scale,
        }
        for power in samples:
            data["power_ac"] = power
            self.p.processValues({"table": self.table, "offset": 0}, data)

    def test_power_and_total_energy_are_whole_numbers(self):
        # average of 5.5 and 6.04696 is 5.77348, which used to be shown as "5.77348 Watt"
        self._process([5.5, 6.04696])
        power = self.devices[inverters.InverterUnit.POWER_AC].sValue
        energy = self.devices[inverters.InverterUnit.ENERGY_TOTAL].sValue
        self.assertEqual(power, "6")
        self.assertEqual(energy, "6;1848000")

    def test_energy_with_negative_scale_is_whole_wh(self):
        # 18480003 * 10**-1 is 1848000.3000000003 Wh
        self._process([1500], energy_total=18480003, energy_total_scale=-1)
        self.assertEqual(self.devices[inverters.InverterUnit.ENERGY_TOTAL].sValue, "1500;1848000")

    def test_counter_rounding_to_stored_value_is_not_rejected(self):
        # stored 1846000, new raw counter 1845999.6 rounds to the same value: not a counter going down
        self.devices[inverters.InverterUnit.ENERGY_TOTAL] = FakeDevice("5;1846000")
        self._process([5], energy_total=18459996, energy_total_scale=-1)
        self.assertEqual(self.devices[inverters.InverterUnit.ENERGY_TOTAL].sValue, "5;1846000")

    def test_unchanged_rounded_value_does_not_update(self):
        self._process([1500.2])
        power = self.devices[inverters.InverterUnit.POWER_AC]
        updates = len(power.updates)
        self._process([1500.2])
        self.assertEqual(power.sValue, "1500")
        self.assertEqual(len(power.updates), updates)

    def test_small_negative_power_is_stored_as_zero(self):
        self.assertEqual(plugin.BasePlugin._without_negative_zero("-0"), "0")
        self.assertEqual(plugin.BasePlugin._without_negative_zero("-0.00"), "0.00")
        self.assertEqual(plugin.BasePlugin._without_negative_zero("-0;1234"), "0;1234")
        self.assertEqual(plugin.BasePlugin._without_negative_zero("-12"), "-12")
        self.assertEqual(plugin.BasePlugin._without_negative_zero("-1;Off"), "-1;Off")

    def test_all_power_and_energy_rows_are_rounded(self):
        for module in TABLES.values():
            for name in dir(module):
                table = getattr(module, name)
                if not (isinstance(table, list) and table and isinstance(table[0], list)):
                    continue
                for row in table:
                    kind = (row[plugin.Column.TYPE], row[plugin.Column.SUBTYPE])
                    fmt = row[plugin.Column.FORMAT]
                    if kind in ((0xF8, 0x01), (0xF3, 0x1D)) or "VA" in str(row[plugin.Column.OPTIONS]):
                        self.assertNotIn("{}", fmt, "{}.{} {}".format(module.__name__, name, row[plugin.Column.NAME]))


if __name__ == "__main__":
    unittest.main()
