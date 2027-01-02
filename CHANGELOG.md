# Change Log

This is the changelog of the Domoticz SolarEdge_ModbusTCP plugin.

## [2.2.4] - 2027-01-02

### Changed

- After a failed read the plugin reconnects on the next poll. That reconnect no longer runs the whole detection again (inverter type, meter and battery scan), so the log no longer looks like a restart. Detection now runs only once, at startup.

## [2.2.3] - 2027-01-01

### Fixed

- When a field was missing or not available, every reading kept one extra reference to the last device (cos-phi for an inverter). On stop Domoticz then logged "Reference Count not correct, expected 1 found ...". Errors are no longer kept with their traceback.

## [2.2.2] - 2027-01-01

### Fixed

- At night the inverter reports the DC current as not available. "DC Current" now goes to 0 A, and this is logged only at the debug level (Extra) instead of every 15 minutes in the normal log.

## [2.2.1] - 2026-12-31

### Fixed

- pymodbus 3.17 support. The plugin did not load with pymodbus 3.17, because `pymodbus.pdu.register_message` no longer exists; the compatibility layer now uses `PDUreadHoldingRegisters`.
- With pymodbus 3.17 a connection reset by the inverter comes through as `ModbusIOException`. It is now handled like the other connection errors instead of ending in a traceback.

## [2.2.0] - 2026-12-31

### Fixed

- Power samples were added twice per reading to the average (three times for meters), so the average covered only part of the 5 minutes and "Power" differed slightly from the power in "Total Energy".
- Registers that the inverter reports as "not implemented" (0x8000) no longer show up as values such as -327.68 °C or -3276.8 W. Power then counts as 0 W; other devices keep their previous value.
- cos-phi was cut off to 0 or 1; it is now read as a decimal value.
- Two meters of the same type no longer share their averages.
- Meters and batteries keep their own unit numbers when another meter or battery does not answer during discovery.
- A meter or battery that is briefly missing, or a connection error during discovery, no longer ends in a traceback.
- Battery: "Total Exported Energy" now shows the discharge power instead of the charge power, and the statuses "Preserve Charge", "Idle" and "Power Saving" are recognised. Not tested on a real battery.
- An interval of 60 seconds no longer makes Domoticz report that the plugin is not responding.

### Changed

- Meters and batteries are looked up once instead of on every heartbeat, which saves Modbus requests.
- Repeating warnings are logged once per 15 minutes at the normal log level, or when they change.
- An energy counter that stays lower than the stored value for 15 minutes is accepted as a reset, for example after replacing the inverter. A counter of 0 is still never stored.
- Added unit tests (`tests/test_review_fixes.py`).

## [2.1.9] - 2026-12-31

### Fixed

- Long decimals in Domoticz, such as "5.77348 Watt" on the Total Energy device. Power values are an average of several samples and were stored unrounded. Power (W, VA, VAr) and energy counters (Wh) of inverters, meters and batteries are now stored as whole numbers. Values that already had a fixed number of decimals (current, voltage, frequency, temperature, power factor) are unchanged.
- A small negative power that rounds to zero is stored as "0" instead of "-0".
- The check that an energy counter never goes down now compares whole Wh, so a counter that only differs by rounding is not skipped.

### Changed

- Added unit tests for rounding (`tests/test_rounding.py`).

## [2.1.8] - 2026-12-01

### Fixed

- Flat stretches at 0 W followed by spikes in the production graph. Now and then the inverter answers with a block of registers that is all zeros, which decoded as 0 W and a lifetime energy counter of 0. An inverter reading with a total energy of 0 (the SunSpec "not implemented" value) is now skipped as a whole, so the devices keep their previous values, and it is logged at the normal log level.
- An energy counter (kWh device) is never stored when it is lower than the value already in Domoticz. This also covers meters and batteries.

### Changed

- Added unit tests for skipping zero readings (`tests/test_zero_readings.py`).

## [2.1.7] - 2026-11-30

### Fixed

- A connection reset by the inverter (`ConnectionResetError: [Errno 104] Connection reset by peer`) or a socket timeout during `onHeartbeat` no longer ends in a traceback. Plain socket errors (`OSError`) are now handled like pymodbus' `ConnectionException`: the plugin closes the connection, reconnects once and retries, and otherwise logs one line and reconnects on the next heartbeat.

### Changed

- Added unit tests for the connection reset handling (`tests/test_connection_reset.py`).

## [2.1.6] - 2026-11-29

### Fixed

- pymodbus 3.9+ compatibility layer: `decode_string` returns the raw bytes again instead of crashing on non-UTF-8 characters.

### Changed

- requirements.txt and README list the tested pymodbus versions (3.6.9 and 3.16.2).
- Removed `__pycache__` from the repository and added a `.gitignore`.
- Added unit tests for `decode_string` (`python3 -m unittest discover -s tests`).

## [2.0.4] - 2023-07-23

This is a pre-release of the 2.x.x version of the plugin which will support reading meter and battery data next to the inverter data.

> This is an Alpha version!
> Use at your own risk, but be aware that historical (battery) information may be lost in next versions!

### Fixed

- Updated the formatting of SOE and SOH values of the batteries. Thank you [Peter Vermaas](https://github.com/PeterVermaas)!

## [2.0.3] - 2022-12-28

This is a pre-release of the 2.x.x version of the plugin which will support reading meter and battery data next to the inverter data.

> This is an Alpha version!
> Use at your own risk, but be aware that historical (battery) information may be lost in next versions!

### Added

A battery table has been added to process the information returned by the inverter.
This is a first attempt to display battery information in Domoticz.
The devices in Domoticz may not show correct information at this point in time.

### Fixed

- The plugin now provides an option to select if it should scan for batteries and/or meters.
  This allows skipping ghost devices reported by the inverter.

## [2.0.2] - 2022-10-29

This is a pre-release of the 2.x.x version of the plugin which will support reading meter and battery data next to the inverter data.

### Added

Tested with the latest version (0.7.2) of the solaredge_modbus library.

### Changed

During testing it was found that certain inverters return battery information while there were no batteries attached to the inverter.
First investigations shows that this might be an issue caused by the solaredge_modbus library.
We will contact the developer of that library to further investigate.
For now, battery support has been turned off.

### Fixed

- In certain situations, the plugin could run into uninitialized variables.
- The timeout value used for communication with the inverter has been increased (from 5 to 15 seconds).

## [2.0.1] - 2022-10-02

This is a pre-release of the 2.x.x version of the plugin which will support reading meter and battery data next to the inverter data.

### Contributors

Many thanks to @sorinpopa for allowing me to use his inverter for testing the new functionality

### Changed

This is a major rewrite of the plugin and is only tested by a very small group of users so far.
And although it was tested by them, we may not yet have found all issues with it.

We would love to receive feedback on this version in the Discussions before we are going to release it to the public!

This version of the plugin now supports reading 3 meters and 2 batteries (limits set by SolarEdge specification).

The plugin uses tables to map the values returned by the inverter to devices recognized by Domoticz:
- This version has been tested with the SE-MTR-3Y-400V-A meter which is reported as "Wye 3P1N Three Phase Meter" in the plugin
- We added the "Single Phase Meter" meter table based on the "Wye 3P1N Three Phase Meter"
  - This is a best guess and needs confirmation from the community
- We have not added any specific battery table yet, since we need actual data to implement the tables

The plugin will use a table with all potential values as returned by SolarEdge and
may therefore display values that are not applicable for that particular type of meter.
When you encounter this, please share your meter data in the Discussions so we can refine the meter tables.

We have not defined any battery table at this moment.
When you have a battery attached to your inverter, please share your data in the Discussions so we can build those tables.

## [1.1.1] - 2022-09-18

This is the latest and last version of the 1.x.x series of the plugin.
The 1.x.x. versions only supports reading inverter data
and does not support meters and batteries.

### Added

- It is now possible to set the Modbus device address

### Changed

- Switched to [solaredge_modbus](https://github.com/nmakel/solaredge_modbus) library version 0.7.0
    - Renamed various P1/P2/P3 values to L1/L2/L3


## [version] - yyyy-mm-dd
### Added
### Changed
### Fixed
