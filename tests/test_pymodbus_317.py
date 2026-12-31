"""Tests for pymodbus 3.17 support.

Run from the repository root: python3 -m unittest discover -s tests
Needs pymodbus installed.
"""

import importlib.util
import os
import sys
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load_plugin():
    for name in ("Domoticz", "solaredge_modbus", "inverters", "meters", "batteries"):
        sys.modules.setdefault(name, types.ModuleType(name))
    helpers = types.ModuleType("helpers")
    helpers.LogLevels = types.SimpleNamespace(NORMAL=0, VERBOSE=1, EXTRA=2, MAX=3)
    helpers.DomoLog = lambda level, message: None
    helpers.SetLogLevel = lambda level: None
    sys.modules["helpers"] = helpers
    spec = importlib.util.spec_from_file_location("se_plugin_317", os.path.join(ROOT, "plugin.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


plugin = _load_plugin()


class PymodbusCompatTest(unittest.TestCase):
    def test_legacy_modules_are_importable(self):
        from pymodbus.constants import Endian  # noqa: F401
        from pymodbus.payload import BinaryPayloadDecoder  # noqa: F401
        from pymodbus.register_read_message import ReadHoldingRegistersResponse
        from pymodbus.client.sync import ModbusTcpClient  # noqa: F401
        self.assertTrue(hasattr(ReadHoldingRegistersResponse, "registers") or
                        "registers" in ReadHoldingRegistersResponse.__init__.__code__.co_varnames)

    def test_modbus_io_error_counts_as_connection_error(self):
        from pymodbus.exceptions import ModbusIOException
        self.assertTrue(issubclass(ModbusIOException, plugin.CONNECTION_ERRORS))


if __name__ == "__main__":
    unittest.main()
