"""Tests for handling a dropped TCP connection during onHeartbeat.

Run from the repository root: python3 -m unittest discover -s tests
Needs pymodbus installed.

The inverter now and then resets the Modbus TCP connection. pymodbus then raises a
plain ConnectionResetError (an OSError) from socket.recv instead of its own
ConnectionException. That must not escape onHeartbeat as a traceback.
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
    spec = importlib.util.spec_from_file_location("se_plugin_reset", os.path.join(ROOT, "plugin.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


plugin = _load_plugin()


class FakeInverter:
    """Stands in for solaredge_modbus.Inverter; read_all fails `failures` times."""

    def __init__(self, failures, error=None):
        self.failures = failures
        self.error = error or ConnectionResetError(104, "Connection reset by peer")
        self.is_connected = True
        self.reads = 0
        self.connects = 0

    def connected(self):
        return self.is_connected

    def connect(self):
        self.connects += 1
        self.is_connected = True
        return True

    def disconnect(self):
        self.is_connected = False

    def read_all(self):
        self.reads += 1
        if self.reads <= self.failures:
            raise self.error
        return {"c_model": "SE5K", "power_ac": 1234}


def _make_plugin(inverter):
    p = plugin.BasePlugin()
    p.inverter = inverter
    p.inverter_address, p.inverter_port, p.inverter_unit = "192.0.2.1", 1502, 1
    p.device_dictionary = {"Inverter": {"type": "inverter", "table": [("dummy",)]}}
    p.processed = []
    p.processValues = lambda details, values: p.processed.append(values)
    return p


class ConnectionResetTest(unittest.TestCase):
    def setUp(self):
        LOG.clear()

    def test_reset_is_a_connection_error(self):
        self.assertTrue(issubclass(ConnectionResetError, plugin.CONNECTION_ERRORS))
        self.assertTrue(issubclass(plugin.ConnectionException, plugin.CONNECTION_ERRORS))

    def test_single_reset_recovers_within_same_heartbeat(self):
        inverter = FakeInverter(failures=1)
        p = _make_plugin(inverter)

        p.onHeartbeat()

        self.assertEqual(len(p.processed), 1)
        self.assertEqual(p.processed[0]["power_ac"], 1234)
        self.assertEqual([m for lvl, m in LOG if lvl == 0], [])

    def test_persistent_reset_does_not_raise(self):
        inverter = FakeInverter(failures=100)
        p = _make_plugin(inverter)

        p.onHeartbeat()  # must not raise ConnectionResetError

        self.assertEqual(p.processed, [])
        self.assertFalse(inverter.connected())
        normal = [m for lvl, m in LOG if lvl == 0]
        self.assertTrue(any("ConnectionResetError" in m for m in normal), normal)
        self.assertFalse(any("Traceback" in m for m in normal))

    def test_next_heartbeat_reconnects_and_reads(self):
        inverter = FakeInverter(failures=100)
        p = _make_plugin(inverter)
        p.onHeartbeat()
        self.assertFalse(inverter.connected())

        # Inverter is back: the next heartbeat reconnects and the one after reads again.
        inverter.failures = 0
        p.retryafter = plugin.datetime.now()
        p.connectToInverter = lambda: inverter.connect()
        p.onHeartbeat()
        self.assertTrue(inverter.connected())
        p.onHeartbeat()
        self.assertEqual(len(p.processed), 1)

    def test_timeout_is_handled_too(self):
        inverter = FakeInverter(failures=100, error=TimeoutError("timed out"))
        p = _make_plugin(inverter)

        p.onHeartbeat()

        self.assertEqual(p.processed, [])


if __name__ == "__main__":
    unittest.main()
