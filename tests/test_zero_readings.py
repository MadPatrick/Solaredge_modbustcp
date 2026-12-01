"""Tests for skipping zero readings from the inverter.

Run from the repository root: python3 -m unittest discover -s tests

Now and then the inverter answers with registers that are all zeros. That decoded as
0 W and a lifetime energy counter of 0, which Domoticz drew as a flat 0 followed by
a spike. Such readings must be skipped and the devices must keep their values.
"""

import importlib.util
import os
import sys
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = []


def _load_plugin():
    for name in ("Domoticz", "solaredge_modbus", "inverters", "meters", "batteries"):
        sys.modules.setdefault(name, types.ModuleType(name))
    helpers = types.ModuleType("helpers")
    helpers.LogLevels = types.SimpleNamespace(NORMAL=0, VERBOSE=1, EXTRA=2, MAX=3)
    helpers.DomoLog = lambda level, message: LOG.append((level, message))
    helpers.SetLogLevel = lambda level: None
    sys.modules["helpers"] = helpers
    spec = importlib.util.spec_from_file_location("se_plugin_zero", os.path.join(ROOT, "plugin.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


plugin = _load_plugin()


class FakeDevice:
    def __init__(self, sValue):
        self.sValue = sValue
        self.nValue = 0
        self.updates = []

    def Update(self, nValue, sValue, TimedOut=0):
        self.updates.append(sValue)
        self.sValue = sValue


# ID, NAME, TYPE, SUBTYPE, SWITCHTYPE, OPTIONS, MODBUSNAME, MODBUSSCALE, FORMAT,
# PREPEND_ROW, PREPEND_MATH, APPEND_MATH, LOOKUP, MATH
TABLE = [
    [9, "Status", 0xF3, 0x13, 0x00, {}, "status", None, "{}", None, None, None, None, None],
    [1, "Power", 0xF8, 0x01, 0x00, {}, "power_ac", "power_ac_scale", "{}", None, None, None, None, None],
    [2, "Total Energy", 0xF3, 0x1D, 0x04, {}, "energy_total", "energy_total_scale", "{};{}", 1, None, None, None, None],
]


class FakeInverter:
    def __init__(self, values):
        self.values = values

    def connected(self):
        return True

    def read_all(self):
        return dict(self.values)


def _make_plugin(values, devices):
    plugin.Devices = devices
    p = plugin.BasePlugin()
    p.inverter = FakeInverter(values)
    p.do_math = False
    p.device_dictionary = {"Inverter": {"type": "inverter", "offset": 0, "table": TABLE}}
    return p


GOOD = {"power_ac": 1500, "power_ac_scale": 0, "energy_total": 30001000, "energy_total_scale": 0}
ZERO = {"power_ac": 0, "power_ac_scale": 0, "energy_total": 0, "energy_total_scale": 0}


class ZeroReadingTest(unittest.TestCase):
    def setUp(self):
        LOG.clear()
        self.devices = {1: FakeDevice("1400"), 2: FakeDevice("1400;30000000")}

    def test_good_reading_updates_devices(self):
        _make_plugin(GOOD, self.devices).onHeartbeat()
        self.assertEqual(self.devices[1].sValue, "1500")
        self.assertEqual(self.devices[2].sValue, "1500;30001000")

    def test_all_zero_reading_is_skipped(self):
        _make_plugin(ZERO, self.devices).onHeartbeat()
        self.assertEqual(self.devices[1].updates, [])
        self.assertEqual(self.devices[2].updates, [])
        normal = [m for lvl, m in LOG if lvl == 0]
        self.assertTrue(any("invalid reading" in m for m in normal), normal)

    def test_counter_going_down_is_not_stored(self):
        values = dict(GOOD, energy_total=29000000)
        _make_plugin(values, self.devices).onHeartbeat()
        self.assertEqual(self.devices[1].sValue, "1500")
        self.assertEqual(self.devices[2].updates, [])
        normal = [m for lvl, m in LOG if lvl == 0]
        self.assertTrue(any("Skipped implausible energy counter" in m for m in normal), normal)

    def test_new_device_without_counter_is_filled(self):
        self.devices[2] = FakeDevice("")
        _make_plugin(GOOD, self.devices).onHeartbeat()
        self.assertEqual(self.devices[2].sValue, "1500;30001000")

    def test_meter_counter_that_is_always_zero_still_updates(self):
        # e.g. an export counter on a meter phase that never exports
        self.devices[2] = FakeDevice("0;0")
        p = _make_plugin(dict(GOOD, power_ac=0, energy_total=0), self.devices)
        p.device_dictionary["Inverter"]["type"] = "meter"
        p.inverter.meters = lambda: {"Inverter": p.inverter}
        p.onHeartbeat()
        self.assertEqual(self.devices[2].updates, [])  # unchanged value, no update needed
        self.assertFalse(any("Skipped" in m for lvl, m in LOG if lvl == 0))


if __name__ == "__main__":
    unittest.main()
