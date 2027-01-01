"""Tests for the fixes from the code review of December 2026 (v2.2.0).

Run from the repository root: python3 -m unittest discover -s tests

Uses the real device tables of the plugin.
"""

import enum
import importlib.util
import os
import sys
import types
import unittest
from datetime import datetime, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = []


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
        domoticz.Log = lambda message: LOG.append(message)
        domoticz.Heartbeat = lambda seconds: LOG.append(("heartbeat", seconds))
        sys.modules["Domoticz"] = domoticz
        se = types.ModuleType("solaredge_modbus")
        se.INVERTER_STATUS_MAP = ["Undefined", "Off", "Sleeping", "Grid Monitoring", "Producing"]
        se.BATTERY_STATUS_MAP = ["Off"]
        se.sunspecDID = enum.Enum("sunspecDID", {
            "SINGLE_PHASE_INVERTER": 101, "THREE_PHASE_INVERTER": 103,
            "SINGLE_PHASE_METER": 201, "WYE_THREE_PHASE_METER": 203,
        })
        se.C_SUNSPEC_DID_MAP = {"101": "Single Phase Inverter", "103": "Three Phase Inverter",
                                "201": "Single Phase Meter", "203": "Wye 3P1N Three Phase Meter"}
        sys.modules["solaredge_modbus"] = se
        _load("helpers", "helpers.py")
        tables = {
            "inverters": _load("inverters", "inverters.py"),
            "meters": _load("meters", "meters.py"),
            "batteries": _load("batteries", "batteries.py"),
        }
        plugin = _load("se_plugin_review", "plugin.py")
        return plugin, tables
    finally:
        for name, module in saved.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module


plugin, TABLES = _load_modules()
inverters = TABLES["inverters"]
meters = TABLES["meters"]
batteries = TABLES["batteries"]
Column = plugin.Column


class FakeDevice:
    def __init__(self, sValue=""):
        self.sValue = sValue
        self.nValue = 0
        self.updates = []

    def Update(self, nValue, sValue, TimedOut=0):
        self.updates.append(sValue)
        self.sValue = sValue


def _row(table, unit):
    return next(row for row in table if row[Column.ID] == unit)


class Base(unittest.TestCase):
    def setUp(self):
        del LOG[:]
        self.p = plugin.BasePlugin()
        self.p.do_math = True
        plugin.SetLogLevel(plugin.LogLevels.NORMAL)

    def _inverter(self, source_table, sValues=None):
        details = {"type": "inverter", "offset": 0}
        details.update(self.p._device_table("Inverter", source_table))
        self.p.device_dictionary["Inverter"] = details
        self.devices = {row[Column.ID]: FakeDevice() for row in details["table"]}
        for unit, value in (sValues or {}).items():
            self.devices[unit] = FakeDevice(value)
        plugin.Devices = self.devices
        return details


class AverageTest(Base):
    def test_power_sample_is_added_once_per_reading(self):
        details = self._inverter(inverters.THREE_PHASE_INVERTER)
        self.p.processValues(details, {"power_ac": 1000, "power_ac_scale": 0,
                                       "energy_total": 5000, "energy_total_scale": 0})
        average = _row(details["table"], inverters.InverterUnit.POWER_AC)[Column.MATH]
        self.assertEqual(len(average.samples), 1)

    def test_power_and_total_energy_show_the_same_power(self):
        details = self._inverter(inverters.THREE_PHASE_INVERTER)
        for power in (1000, 1003, 1010):
            self.p.processValues(details, {"power_ac": power, "power_ac_scale": 0,
                                           "energy_total": 5000, "energy_total_scale": 0})
        power = self.devices[inverters.InverterUnit.POWER_AC].sValue
        energy = self.devices[inverters.InverterUnit.ENERGY_TOTAL].sValue
        self.assertEqual(energy.split(";")[0], power)

    def test_meter_power_is_added_once_for_power_export_and_import(self):
        details = {"type": "meter", "offset": 25}
        details.update(self.p._device_table("Meter1", meters.WYE_THREE_PHASE_METER))
        plugin.Devices = {row[Column.ID] + 25: FakeDevice() for row in details["table"]}
        data = {"power": -500, "power_scale": 0, "export_energy_active": 10, "import_energy_active": 20,
                "energy_active_scale": 0}
        self.p.processValues(details, data)
        average = _row(details["table"], meters.MeterUnit.POWER)[Column.MATH]
        self.assertEqual(len(average.samples), 1)
        self.assertEqual(plugin.Devices[25 + meters.MeterUnit.IMPORT_ENERGY_ACTIVE].sValue, "500;20")
        self.assertEqual(plugin.Devices[25 + meters.MeterUnit.EXPORT_ENERGY_ACTIVE].sValue, "0;10")

    def test_each_device_has_its_own_table(self):
        first = self.p._device_table("Meter1", meters.WYE_THREE_PHASE_METER)["table"]
        second = self.p._device_table("Meter2", meters.WYE_THREE_PHASE_METER)["table"]
        a = _row(first, meters.MeterUnit.POWER)[Column.MATH]
        b = _row(second, meters.MeterUnit.POWER)[Column.MATH]
        self.assertIsNot(a, b)
        self.assertIsNot(a, _row(meters.WYE_THREE_PHASE_METER, meters.MeterUnit.POWER)[Column.MATH])

    def test_rediscovery_keeps_the_table_and_its_samples(self):
        details = self._inverter(inverters.THREE_PHASE_INVERTER)
        again = self.p._device_table("Inverter", inverters.THREE_PHASE_INVERTER)
        self.assertIs(again["table"], details["table"])


class NotImplementedTest(Base):
    def test_not_implemented_temperature_keeps_previous_value(self):
        details = self._inverter(inverters.THREE_PHASE_INVERTER,
                                 {inverters.InverterUnit.TEMPERATURE: "41.50"})
        self.p.processValues(details, {"temperature": -32768, "temperature_scale": -2})
        self.assertEqual(self.devices[inverters.InverterUnit.TEMPERATURE].sValue, "41.50")
        self.assertTrue(any("not available" in str(m) for m in LOG))

    def test_not_implemented_scale_keeps_previous_value(self):
        details = self._inverter(inverters.THREE_PHASE_INVERTER,
                                 {inverters.InverterUnit.FREQUENCY: "50.00"})
        self.p.processValues(details, {"frequency": 5000, "frequency_scale": -32768})
        self.assertEqual(self.devices[inverters.InverterUnit.FREQUENCY].sValue, "50.00")

    def test_not_implemented_power_counts_as_zero(self):
        details = self._inverter(inverters.THREE_PHASE_INVERTER, {inverters.InverterUnit.ENERGY_TOTAL: "0;5000"})
        self.p.processValues(details, {"power_ac": -32768, "power_ac_scale": -1,
                                       "energy_total": 5001, "energy_total_scale": 0})
        self.assertEqual(self.devices[inverters.InverterUnit.POWER_AC].sValue, "0")
        self.assertEqual(self.devices[inverters.InverterUnit.ENERGY_TOTAL].sValue, "0;5001")

    def test_not_implemented_dc_current_counts_as_zero_without_normal_log(self):
        details = self._inverter(inverters.THREE_PHASE_INVERTER,
                                 {inverters.InverterUnit.CURRENT_DC: "1.25"})
        self.p.processValues(details, {"current_dc": -32768, "current_dc_scale": -2})
        self.assertEqual(self.devices[inverters.InverterUnit.CURRENT_DC].sValue, "0.00")
        self.assertFalse(any("current_dc" in str(m) for m in LOG))

    def test_not_implemented_dc_current_is_logged_at_extra_level(self):
        plugin.SetLogLevel(plugin.LogLevels.EXTRA)
        details = self._inverter(inverters.THREE_PHASE_INVERTER)
        self.p.processValues(details, {"current_dc": -32768, "current_dc_scale": -2})
        self.assertTrue(any("current_dc as not available; using 0" in str(m) for m in LOG))
        self.assertFalse(any("keeping the previous values" in str(m) for m in LOG))

    def test_not_available_field_keeps_no_reference_to_devices(self):
        import gc
        details = self._inverter(inverters.THREE_PHASE_INVERTER)
        device = self.devices[inverters.InverterUnit.COSPHI]
        data = {"temperature": -32768, "temperature_scale": -2, "cosphi": 0.98}
        was_enabled = gc.isenabled()
        gc.disable()
        try:
            self.p.processValues(details, data)
            before = sys.getrefcount(device)
            for _ in range(5):
                self.p.processValues(details, data)
            self.assertEqual(sys.getrefcount(device), before)
        finally:
            if was_enabled:
                gc.enable()

    def test_power_factor_is_not_a_power_row(self):
        row = _row(inverters.THREE_PHASE_INVERTER, inverters.InverterUnit.POWER_FACTOR)
        self.assertFalse(plugin.BasePlugin._is_power_row(row))


class CosPhiTest(unittest.TestCase):
    def test_cosphi_is_read_as_float(self):
        inverter = types.SimpleNamespace(registers={
            "cosphi": (0xf002, 2, "HOLDING", "FLOAT32", int, "CosPhi", "", 3),
            "status": (0x9cab, 1, "HOLDING", "UINT16", int, "Status", [], 2),
        })
        plugin.BasePlugin._fix_register_types(inverter)
        self.assertIs(inverter.registers["cosphi"][4], float)
        self.assertEqual(inverter.registers["cosphi"][0], 0xf002)
        self.assertIs(inverter.registers["status"][4], int)


class CounterTest(Base):
    def test_lower_counter_is_rejected_and_logged_once(self):
        details = self._inverter(inverters.THREE_PHASE_INVERTER, {inverters.InverterUnit.ENERGY_TOTAL: "0;5000"})
        data = {"power_ac": 0, "power_ac_scale": 0, "energy_total": 4000, "energy_total_scale": 0}
        for _ in range(5):
            data["energy_total"] += 1  # a live counter must not make it a new warning
            self.p.processValues(details, data)
        self.assertEqual(self.devices[inverters.InverterUnit.ENERGY_TOTAL].sValue, "0;5000")
        self.assertEqual(sum("Skipped implausible" in str(m) for m in LOG), 1)

    def test_counter_that_stays_lower_is_accepted_as_reset(self):
        details = self._inverter(inverters.THREE_PHASE_INVERTER, {inverters.InverterUnit.ENERGY_TOTAL: "0;5000"})
        data = {"power_ac": 0, "power_ac_scale": 0, "energy_total": 4000, "energy_total_scale": 0}
        self.p.processValues(details, data)
        self.assertEqual(self.devices[inverters.InverterUnit.ENERGY_TOTAL].sValue, "0;5000")
        unit = inverters.InverterUnit.ENERGY_TOTAL
        self.p.counter_lower_since[unit] = datetime.now() - plugin.COUNTER_RESET_AFTER - timedelta(seconds=1)
        self.p.processValues(details, data)
        self.assertEqual(self.devices[unit].sValue, "0;4000")

    def test_counter_going_back_up_clears_the_reset_timer(self):
        details = self._inverter(inverters.THREE_PHASE_INVERTER, {inverters.InverterUnit.ENERGY_TOTAL: "0;5000"})
        self.p.processValues(details, {"power_ac": 0, "power_ac_scale": 0, "energy_total": 4000, "energy_total_scale": 0})
        self.p.processValues(details, {"power_ac": 0, "power_ac_scale": 0, "energy_total": 5001, "energy_total_scale": 0})
        self.assertNotIn(inverters.InverterUnit.ENERGY_TOTAL, self.p.counter_lower_since)


class BatteryTest(Base):
    def test_discharging_power_goes_to_exported_energy(self):
        details = {"type": "battery", "offset": 0}
        details.update(self.p._device_table("Battery1", batteries.OTHER_BATTERY))
        plugin.Devices = {row[Column.ID]: FakeDevice() for row in details["table"]}
        data = {"instantaneous_power": -800.0,
                "lifetime_export_energy_counter": 100, "lifetime_import_energy_counter": 200}
        self.p.processValues(details, data)
        self.assertEqual(plugin.Devices[batteries.BatteryUnit.LIFE_EXPORT_ENERGY_COUNT].sValue, "800;100")
        self.assertEqual(plugin.Devices[batteries.BatteryUnit.LIFE_IMPORT_ENERGY_COUNT].sValue, "0;200")

    def test_battery_status_idle(self):
        details = {"type": "battery", "offset": 0}
        details.update(self.p._device_table("Battery1", batteries.OTHER_BATTERY))
        plugin.Devices = {batteries.BatteryUnit.STATUS: FakeDevice()}
        self.p.processValues(details, {"status": 7})
        self.assertEqual(plugin.Devices[batteries.BatteryUnit.STATUS].sValue, "Idle")


class HeartbeatTest(Base):
    def _start(self, interval):
        plugin.Parameters = {"Mode6": "0", "Mode1": "No", "Mode4": "Yes", "Mode2": str(interval),
                             "Mode5": "0", "Address": "127.0.0.1", "Port": "502", "Mode3": "1"}
        plugin.Images = {}
        plugin.Devices = {}
        self.p._load_device_icon = lambda: None
        self.p.connectToInverter = lambda: None
        del LOG[:]
        self.p.onStart()
        return [m for m in LOG if isinstance(m, tuple) and m[0] == "heartbeat"][-1][1]

    def test_sixty_seconds_uses_two_heartbeats_of_thirty(self):
        self.assertEqual(self._start(60), 30)
        self.assertEqual(self.p.heartbeats_per_poll, 2)
        self.assertEqual(self.p.max_samples, 5)

    def test_short_interval_reads_every_heartbeat(self):
        self.assertEqual(self._start(5), 5)
        self.assertEqual(self.p.heartbeats_per_poll, 1)

    def test_only_every_second_heartbeat_polls(self):
        self._start(60)
        calls = []
        self.p.connectToInverter = lambda: calls.append(1)
        for _ in range(4):
            self.p.onHeartbeat()
        self.assertEqual(len(calls), 2)


class DiscoveryTest(Base):
    def test_meter_offset_follows_meter_number(self):
        class FakeSource:
            def read_all(self):
                return {"c_sunspec_did": 999}

        class FakeInverter:
            def meters(self):
                # Meter1 is missing this time; Meter2 must keep its own unit numbers
                return {"Meter2": FakeSource()}

        self.p.inverter = FakeInverter()
        self.p.addUpdateDevices = lambda name: None
        self.assertTrue(self.p._scan_components("meter"))
        details = self.p.device_dictionary["Meter2"]
        self.assertEqual(details["offset"], max(inverters.InverterUnit) + max(meters.MeterUnit))
        self.assertIsInstance(details["source"], FakeSource)

    def test_meter_read_uses_discovered_source(self):
        class FakeSource:
            def read_all(self):
                return {"power": 1}

        details = {"type": "meter", "offset": 25, "table": [], "source": FakeSource()}
        self.assertEqual(self.p.readDeviceValuesWithRetry("Meter1", details), {"power": 1})

    def test_connection_error_during_meter_scan_is_handled(self):
        class FakeSource:
            def read_all(self):
                raise OSError("Connection reset by peer")

        class FakeInverter:
            def meters(self):
                return {"Meter1": FakeSource()}

            def disconnect(self):
                pass

            def connect(self):
                pass

        self.p.inverter = FakeInverter()
        self.assertFalse(self.p._scan_components("meter"))
        self.assertNotIn("Meter1", self.p.device_dictionary)


if __name__ == "__main__":
    unittest.main()
