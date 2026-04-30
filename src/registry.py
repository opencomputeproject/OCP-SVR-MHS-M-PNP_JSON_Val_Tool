# SPDX-FileCopyrightText: 2026 Intel Corporation
# SPDX-License-Identifier: MIT

"""Registry classes for component indexing and lookup."""

import logging
from typing import Dict, List, Optional, Any, Set

from .components import DeviceComponent, ConnectorComponent, BusComponent


class DeviceRegistry:
    """Registry for indexed device component lookup."""

    def __init__(self, devices: List[Dict[str, Any]]):
        self._items: Dict[str, DeviceComponent] = {}
        self._seen_ids: Set[str] = set()
        for device in devices:
            identifier = device.get("Identifier")
            if identifier:
                if identifier in self._seen_ids:
                    logging.warning(f"Duplicate device identifier found: {identifier}. Skipping duplicate.")
                    continue
                self._seen_ids.add(identifier)
                self._items[identifier] = DeviceComponent(identifier, device)

    def exists(self, identifier: str) -> bool:
        """Check if device exists."""
        return identifier in self._items

    def get(self, identifier: str) -> Optional[DeviceComponent]:
        """Get device by identifier."""
        return self._items.get(identifier)


class ConnectorRegistry:
    """Registry for indexed connector component lookup."""

    def __init__(self, connectors: Dict[str, List[Dict[str, Any]]]):
        self._items_by_id: Dict[str, ConnectorComponent] = {}
        self._items_by_type: Dict[str, Dict[str, ConnectorComponent]] = {}
        self._seen_ids: Set[str] = set()

        for connector_type, elements in connectors.items():
            self._items_by_type.setdefault(connector_type, {})

            for element in elements:
                identifier = element.get("Identifier")
                if identifier:
                    if identifier in self._seen_ids:
                        logging.warning(f"Duplicate connector identifier found: {identifier}. Skipping duplicate.")
                        continue
                    self._seen_ids.add(identifier)
                    item = ConnectorComponent(identifier, connector_type, element)
                    self._items_by_type[connector_type][identifier] = item
                    self._items_by_id[identifier] = item

                if connector_type == "MemorySubsystems" and "Slots" in element:
                    for slot in element.get("Slots", []):
                        slot_id = slot.get("Identifier")
                        if slot_id:
                            if slot_id in self._seen_ids:
                                logging.warning(f"Duplicate connector identifier found: {slot_id}. Skipping duplicate.")
                                continue
                            self._seen_ids.add(slot_id)
                            item = ConnectorComponent(slot_id, connector_type, slot)
                            self._items_by_type[connector_type][slot_id] = item
                            self._items_by_id[slot_id] = item

    def exists(self, identifier: str, connector_type: Optional[str] = None) -> bool:
        """Check if connector exists globally or within a type."""
        if connector_type:
            return identifier in self._items_by_type.get(connector_type, {})
        return identifier in self._items_by_id

    def get(self, identifier: str) -> Optional[ConnectorComponent]:
        """Get connector by identifier."""
        return self._items_by_id.get(identifier)


class BusRegistry:
    """Registry for indexed bus component lookup."""

    def __init__(self, buses: Dict[str, List[Dict[str, Any]]]):
        self._items: Dict[str, BusComponent] = {}
        self._seen_ids: Set[str] = set()
        for bus_type, elements in buses.items():
            for element in elements:
                identifier = element.get("Identifier")
                if identifier:
                    if identifier in self._seen_ids:
                        logging.warning(f"Duplicate bus identifier found: {identifier}. Skipping duplicate.")
                        continue
                    self._seen_ids.add(identifier)
                    self._items[identifier] = BusComponent(identifier, element, bus_type)

    def exists(self, identifier: str) -> bool:
        """Check if bus exists."""
        return identifier in self._items

    def get(self, identifier: str) -> Optional[BusComponent]:
        """Get bus by identifier."""
        return self._items.get(identifier)
