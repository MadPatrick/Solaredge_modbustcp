"""A reconnect after a failed read must not run the device detection again.

Run from the repository root: python3 -m unittest discover -s tests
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
    spec = importlib.util.spec_from_file_location("se_plugin_discovery", os.path.join(ROOT, "plugin.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


plugin = _load_plugin()


class FakeInverter:
    def __init__(self):
        self.is_connected = False
        self.reads = 0

    def connected(self):
        return self.is_connected

    def connect(self):
        self.is_connected = True
        return True

    def disconnect(self):
        self.is_connected = False

    def read_all(self):
        self.reads += 1
        return {"c_sunspec_did": 101, "power_ac": 1234}


class ReconnectDiscoveryTest(unittest.TestCase):
    def setUp(self):
        LOG.clear()
        self.inverter = FakeInverter()
        self.p = plugin.BasePlugin()
        self.p.inverter = self.inverter
        self.p.inverter_address, self.p.inverter_port, self.p.inverter_unit = "192.0.2.1", 502, 1
        self.detections = []
        self.p.readDeviceValues = lambda device, name: (self.detections.append(name), device.read_all())[1]

    def test_detection_is_skipped_once_done(self):
        self.p.discovery_done = True
        self.p.connectToInverter()
        self.assertTrue(self.inverter.connected())
        self.assertEqual(self.detections, [])
        messages = [m for level, m in LOG if level == 0]
        self.assertTrue(any("Connection established" in m for m in messages))
        self.assertFalse(any("Inverter type" in m or "scanning" in m for m in messages))

    def test_detection_runs_when_not_done(self):
        self.assertFalse(self.p.discovery_done)
        # Stop right after the first detection read; the rest needs solaredge_modbus.
        self.p.readDeviceValues = lambda device, name: self.detections.append(name)
        self.p.connectToInverter()
        self.assertEqual(self.detections, ["Inverter"])


if __name__ == "__main__":
    unittest.main()
