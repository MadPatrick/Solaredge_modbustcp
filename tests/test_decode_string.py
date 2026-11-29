"""Tests for the pymodbus compatibility layer in plugin.py.

Run from the repository root: python3 -m unittest discover -s tests
Needs pymodbus installed. On pymodbus 3.9+ this tests the compat decoder,
on older versions the native one (both must behave the same).
"""

import importlib.util
import os
import sys
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _registers(data):
    if len(data) % 2:
        data += b"\x00"
    return [int.from_bytes(data[i:i + 2], "big") for i in range(0, len(data), 2)]


def _load_plugin():
    # Stub the Domoticz runtime and plugin modules so only the compat layer runs.
    for name in ("Domoticz", "solaredge_modbus", "inverters", "meters", "batteries"):
        sys.modules.setdefault(name, types.ModuleType(name))
    helpers = types.ModuleType("helpers")
    helpers.DomoLog = helpers.LogLevels = helpers.SetLogLevel = object
    sys.modules["helpers"] = helpers
    spec = importlib.util.spec_from_file_location("se_plugin", os.path.join(ROOT, "plugin.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_load_plugin()
from pymodbus.constants import Endian  # noqa: E402
from pymodbus.payload import BinaryPayloadDecoder  # noqa: E402  (native or compat)


def _decoder(registers):
    # solaredge_modbus always passes big endian byte and word order.
    return BinaryPayloadDecoder.fromRegisters(registers, byteorder=Endian.BIG, wordorder=Endian.BIG)


class DecodeStringTest(unittest.TestCase):
    def decode(self, data, size):
        return _decoder(_registers(data)).decode_string(size)

    def test_ascii_with_padding(self):
        raw = self.decode(b"SolarEdge\x00\x00\x00", 12)
        self.assertIsInstance(raw, bytes)
        self.assertEqual(raw.decode(errors="ignore").replace("\x00", "").rstrip(), "SolarEdge")

    def test_non_utf8_does_not_raise(self):
        raw = self.decode(b"SE\xff\xfe7K\x00\x00", 8)
        self.assertEqual(raw.decode(errors="ignore").replace("\x00", ""), "SE7K")

    def test_returns_requested_size_and_advances(self):
        decoder = _decoder(_registers(b"ABCDEF") + [0x1234])
        self.assertEqual(decoder.decode_string(6), b"ABCDEF")
        self.assertEqual(decoder.decode_16bit_uint(), 0x1234)


if __name__ == "__main__":
    unittest.main()
