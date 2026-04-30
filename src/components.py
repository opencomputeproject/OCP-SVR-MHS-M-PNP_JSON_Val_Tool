# SPDX-FileCopyrightText: 2026 Intel Corporation
# SPDX-License-Identifier: MIT

"""Component data models for hardware validation."""

from typing import Dict, Any, List, Set


ABBREVIATION_TO_FULLNAME = {
    "soc": "SOCs",
    "dimm-slot": "MemorySubsystems",
    "mxio": "Mxios",
    "mpic": "Mpics",
    "ocp-mezz": "OCPMezzanineSlots",
    "cp": "ControlPanels",
    "pdb": "PowerDistributionBoardManagements",
    "rtc": "RealTimeClockBatteries",
    "sci": "SCIs",
    "intrusion": "IntrusionDetection",
    "physical-usb-port": "PhysicalUSBs",
    "fan": "CoolingSubsystems",
    "oem": "OEM",
    "pcie-cem": "PCIe_CEMs",
    "ps": "PowerSupplies",
    "picpwr": "Mpics",
    "drive": "Drives"
}

CONTROLLER_EXCEPTIONS = ["Composites", "IntrusionDetection", "RealTimeClockBatteries"]


class DeviceComponent:
    """Represents a device component with connection metadata."""

    def __init__(self, identifier: str, data: Dict[str, Any]):
        self.identifier = identifier
        self.data = data
        self.connected_bus_ids: Set[str] = {
            bus.get("Identifier")
            for bus in data.get("ConnectedBuses", [])
            if bus.get("Identifier")
        }

    def is_fpga(self) -> bool:
        """Check if this device is an FPGA."""
        return "FPGA" in self.identifier or self.data.get("Type") == "FPGA"

    def is_connected_to(self, bus_identifier: str) -> bool:
        """Check connection to a bus. FPGA requires explicit connection."""
        if self.is_fpga():
            return bus_identifier in self.connected_bus_ids
        return True


class ConnectorComponent:
    """Represents a connector component with connection metadata."""

    def __init__(self, identifier: str, connector_type: str, data: Dict[str, Any]):
        self.identifier = identifier
        self.connector_type = connector_type
        self.data = data
        self.connected_bus_ids: Set[str] = {
            bus.get("Identifier", bus.get("Endpoint"))
            for bus in data.get("ConnectedBuses", [])
            if bus.get("Identifier", bus.get("Endpoint"))
        }

    def is_connected_to(self, bus_identifier: str) -> bool:
        """Check connector connection to a bus."""
        return bus_identifier in self.connected_bus_ids


class BusComponent:
    """Represents a bus component with endpoint discovery."""

    def __init__(self, identifier: str, data: Dict[str, Any], bus_type: str):
        self.identifier = identifier
        self.data = data
        self.bus_type = bus_type

    @staticmethod
    def _collect_endpoints(container: Any, key: str) -> List[str]:
        """Recursively collect endpoint identifiers from nested structures."""
        collected = []
        if isinstance(container, dict):
            for k, value in container.items():
                if k == key and isinstance(value, list):
                    for element in value:
                        endpoint = element.get("Endpoint", element.get("Identifier"))
                        if endpoint:
                            collected.append(endpoint)
                else:
                    collected.extend(BusComponent._collect_endpoints(value, key))
        elif isinstance(container, list):
            for element in container:
                collected.extend(BusComponent._collect_endpoints(element, key))
        return collected

    def _normalized_data(self) -> Dict[str, Any]:
        """Return normalized bus data, handling PCIe fabric wrapping."""
        if self.identifier.upper().startswith("PCIE") and "Fabric" in self.data:
            return self.data.get("Fabric", self.data)
        return self.data

    def connector_exists(self, identifier: str) -> bool:
        """Check if connector endpoint exists in bus."""
        bus_data = self._normalized_data()
        return identifier in set(self._collect_endpoints(bus_data, "Connectors"))

    def device_exists(self, identifier: str) -> bool:
        """Check if device endpoint exists in bus."""
        bus_data = self._normalized_data()
        return identifier in set(self._collect_endpoints(bus_data, "ConnectedDevices"))
