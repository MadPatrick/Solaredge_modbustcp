# Domoticz SolarEdge_ModbusTCP plugin (MOD)

#Personal version
Fork from https://github.com/addiejanssen/domoticz-solaredge-modbustcp-plugin

Adjusted to pymodbus 3.x and python 3.13
Tested with pymodbus 3.6.9, 3.16.2 and 3.17.0 (with solaredge_modbus 0.8.0).
Some bug fixes

## Tests

The tests need pymodbus:

```
pip install -r requirements.txt
python3 -m unittest discover -s tests
```
