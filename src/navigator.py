# SPDX-FileCopyrightText: 2026 Intel Corporation
# SPDX-License-Identifier: MIT

"""Navigation and tree building for component hierarchies."""

import logging
import re
from typing import Dict, List, Optional, Any

from anytree import Node, PreOrderIter

from .components import ABBREVIATION_TO_FULLNAME, CONTROLLER_EXCEPTIONS
from .registry import DeviceRegistry, ConnectorRegistry, BusRegistry
from .validators import load_json


class JSONNavigator:
    """Builds and validates component tree structures."""

    def __init__(self, file_path: str):
        """Initialize navigator with JSON data."""
        self.connectors: Dict[str, List[Dict[str, Any]]] = {}
        self.devices: List[Dict[str, Any]] = []
        self.buses: Dict[str, List[Dict[str, Any]]] = {}
        self.root = None

        self.json_data = load_json(file_path)
        logging.debug("Successfully loaded JSON data from %s", file_path)

        self.set_variables(self.json_data)
        self._initialize_registries()

    def _initialize_registries(self):
        """Initialize component registries from extracted data."""
        self.device_registry = DeviceRegistry(self.devices)
        self.connector_registry = ConnectorRegistry(self.connectors)
        self.bus_registry = BusRegistry(self.buses)

    def connector_exists(self, identifier: str, connector_type: Optional[str] = None) -> bool:
        """Check if connector exists."""
        return self.connector_registry.exists(identifier, connector_type)

    def device_exists(self, identifier: str) -> bool:
        """Check if device exists."""
        return self.device_registry.exists(identifier)

    def set_variables(self, data):
        """Extract components sections from JSON data."""
        for _, elements in data.items():
            if isinstance(elements, dict) and "Connectors" in elements:
                self.connectors = elements.get("Connectors") or {}
            if isinstance(elements, dict) and "Devices" in elements:
                self.devices = elements.get("Devices") or []
            if isinstance(elements, dict) and "Buses" in elements:
                self.buses = elements.get("Buses") or {}

    def find_sci(self, data):
        """Recursively find and process SCI components."""
        if isinstance(data, dict):
            for key, value in data.items():
                if key == "SCIs":
                    for sci in value:
                        sci_identifier = sci.get("Identifier")
                        if not sci_identifier:
                            logging.error("[SCI] Missing Identifier")
                            continue
                        sci_node = Node(sci_identifier, parent=self.root)
                        self.add_buses(sci, sci_node)
                else:
                    self.find_sci(value)
        elif isinstance(data, list):
            for item in data:
                self.find_sci(item)

    def add_buses(self, data, parent):
        """Add bus nodes for connected buses."""
        logging.debug("Adding buses for SCI: %s", parent.name)
        connected_buses = data.get("ConnectedBuses", [])

        for bus in connected_buses:
            bus_identifier = bus.get("Identifier")
            if not bus_identifier:
                logging.error(f"[SCI] {parent.name} has ConnectedBus without Identifier")
                continue
            bus_node = Node(bus_identifier, parent=parent)
            self.add_connectors(bus_node, bus_identifier)

    @staticmethod
    def _get_segments(data):
        """Return segment collection, supporting legacy Trees data."""
        return data.get("Segments", data.get("Trees"))

    def _explore_branch_nodes(self, master_bus, segments, data, parent, seen_segments, node_key, edges_key, label):
        """Generic branch node exploration for hubs and muxes."""
        endpoint_ids = []
        for branch in data.get(node_key, []):
            branch_identifier = branch.get("Identifier", f"UNKNOWN-{label}")
            branch_node = Node(branch_identifier, parent=parent)

            for edge in branch.get(edges_key, []):
                endpoint = edge.get("Endpoint")
                if not endpoint:
                    logging.error(f"[{label}] {branch_identifier} has {edges_key[:-1].lower()} without Endpoint")
                    continue

                endpoint_node = Node(endpoint, parent=branch_node)
                if endpoint in seen_segments:
                    logging.error(f"[BUS SEGMENT] {endpoint} duplicate in {parent.name}")
                else:
                    seen_segments.append(endpoint)

                for segment in segments:
                    segment_identifier = segment.get("Identifier")
                    if not segment_identifier:
                        continue

                    if endpoint == segment_identifier:
                        if "Hubs" in segment:
                            self.explore_hubs(master_bus, segments, segment, endpoint_node, seen_segments)
                            endpoint_ids.append("Hubs")
                        if "MUXes" in segment:
                            self.explore_muxes(master_bus, segments, segment, endpoint_node, seen_segments)
                            endpoint_ids.append("Muxes")
                        endpoint_ids += self.find_endpoints(segment, endpoint_node, [], master_bus)
                        if len(endpoint_ids) == 0:
                            logging.error(f"[{label}] {endpoint_node.name} has no endpoints")

        return endpoint_ids

    def explore_muxes(self, master_bus, segments, data, parent, seen_segments):
        """Explore MUX branches."""
        self._explore_branch_nodes(
            master_bus=master_bus,
            segments=segments,
            data=data,
            parent=parent,
            seen_segments=seen_segments,
            node_key="MUXes",
            edges_key="Channels",
            label="MUX"
        )

    def explore_hubs(self, master_bus, segments, data, parent, seen_segments):
        """Explore HUB branches."""
        self._explore_branch_nodes(
            master_bus=master_bus,
            segments=segments,
            data=data,
            parent=parent,
            seen_segments=seen_segments,
            node_key="Hubs",
            edges_key="Ports",
            label="HUB"
        )

    @staticmethod
    def _resolve_bus_type_key(data, bus_name):
        """Resolve bus type from bus identifier prefix."""
        bus_type = bus_name.rpartition("-")[0].lower()
        bus_type_alt = bus_type.replace("-", "_")
        return next((key for key in data if key.lower() == bus_type or key.lower() == bus_type_alt), None)

    @staticmethod
    def _find_bus_by_identifier(buses, bus_name):
        """Find bus in list by identifier."""
        for bus in buses:
            if bus.get("Identifier") == bus_name:
                return bus
        return None

    def _process_bus_segments(self, bus, parent, bus_name, endpoint_ids, seen_segments, unique_segments):
        """Process bus segment structures."""
        segments = self._get_segments(bus) or []
        for segment in segments:
            segment_identifier = segment.get("Identifier")
            if not segment_identifier:
                logging.error(f"[BUS SEGMENT] missing Identifier in {parent.name}")
                continue

            if segment_identifier in unique_segments:
                logging.error(f"[BUS SEGMENT] {segment_identifier} duplicate in {parent.name}")
                continue

            unique_segments.append(segment_identifier)

            if segment_identifier in seen_segments:
                continue

            child = Node(segment_identifier, parent=parent)
            if "Hubs" in segment:
                self.explore_hubs(bus_name, segments, segment, child, seen_segments)
            if "MUXes" in segment:
                self.explore_muxes(bus_name, segments, segment, child, seen_segments)
            endpoint_ids = self.find_endpoints(segment, child, endpoint_ids, bus_name)

            if len(endpoint_ids) == 0:
                logging.error(f"[BUS SEGMENT] {segment_identifier} has no endpoints.")

        return endpoint_ids

    @staticmethod
    def _validate_parent_bus_link(parent, endpoint_ids):
        """Validate parent bus linkage."""
        if parent.parent and parent.parent.name not in endpoint_ids and parent.parent.name != "root":
            logging.error(f"[BUS] {parent.name} is not connected to its parent: {parent.parent.name}")

    def add_connectors(self, parent, bus_name):
        """Add connector and device nodes for a bus."""
        logging.debug("Adding connectors for bus: %s", bus_name)

        bus_type = self._resolve_bus_type_key(self.buses, bus_name)
        endpoint_ids = []
        seen_segments = []
        unique_segments = []

        if not bus_type:
            logging.error(f"[SCI] {parent.parent.name} connected to not existing bus: {parent.name}")
            return

        bus = self._find_bus_by_identifier(self.buses.get(bus_type, []), bus_name)
        if not bus:
            logging.error(f"[SCI] {parent.parent.name} connected to not existing bus: {parent.name}")
            return

        segments = self._get_segments(bus)
        if segments is not None:
            endpoint_ids = self._process_bus_segments(
                bus,
                parent,
                bus_name,
                endpoint_ids,
                seen_segments,
                unique_segments,
            )
        else:
            endpoint_ids = self.find_endpoints(bus, parent, endpoint_ids, bus_name)

        self._validate_parent_bus_link(parent, endpoint_ids)

    def traverse_devices(self, target, connection):
        """Validate device connection to target bus."""
        if not self.device_exists(connection):
            logging.error(f"[DEVICE] {connection} does not exist")
            return

        device = self.device_registry.get(connection)
        if device and not device.is_connected_to(target):
            logging.error(f"[DEVICE] {connection} is not connected to its parent: {target}")

    def traverse_connectors(self, target, connection):
        """Validate connector connection to target bus."""
        connector_type = connection.rpartition("-")[0].lower()
        connector_type = ABBREVIATION_TO_FULLNAME.get(connector_type, None)

        if not connector_type:
            logging.error(f"[CONNECTOR] {connection} is not connected to its parent: {target}")
            return

        if connector_type not in self.connectors:
            logging.error(f"[CONNECTOR] {connection} type {connector_type} not found in connectors.")
            return

        if not self.connector_exists(connection, connector_type):
            logging.error(f"[CONNECTOR] {connection} is not connected to its parent: {target}")
            return

        connector = self.connector_registry.get(connection)
        if connector and not connector.is_connected_to(target):
            logging.error(f"[CONNECTOR] {connection} is not connected to its parent: {target}")

    def _handle_connector_endpoint(self, connector, parent, endpoint_ids, master_bus):
        """Process connector endpoint."""
        endpoint = connector.get("Endpoint")
        if not endpoint:
            return

        if re.match(r"^SCI.*", endpoint):
            endpoint_ids.append(endpoint)
            return

        Node(endpoint, parent=parent)
        endpoint_ids.append(endpoint)
        self.traverse_connectors(master_bus, endpoint)

    def _handle_device_endpoint(self, connector, parent, endpoint_ids, master_bus):
        """Process device endpoint."""
        node_name = connector.get("Identifier") or connector.get("Endpoint")
        if not node_name:
            return

        self.traverse_devices(master_bus, node_name)
        Node(node_name, parent=parent)
        endpoint_ids.append(node_name)

    def _process_endpoint_collection(self, key, value, parent, endpoint_ids, master_bus):
        """Process list of endpoints."""
        if not isinstance(value, list):
            return

        for connector in value:
            if not isinstance(connector, dict):
                continue

            if key == "Connectors":
                self._handle_connector_endpoint(connector, parent, endpoint_ids, master_bus)
            elif key == "ConnectedDevices":
                self._handle_device_endpoint(connector, parent, endpoint_ids, master_bus)

    def find_endpoints(self, data, parent, endpoint_ids, master_bus):
        """Recursively discover endpoints in nested structures."""
        if isinstance(data, dict):
            for key, value in data.items():
                if key in ["Connectors", "ConnectedDevices"]:
                    self._process_endpoint_collection(key, value, parent, endpoint_ids, master_bus)
                else:
                    self.find_endpoints(value, parent, endpoint_ids, master_bus)
        elif isinstance(data, list):
            for item in data:
                self.find_endpoints(item, parent, endpoint_ids, master_bus)
        return endpoint_ids

    def traverse_buses(self, target, endpoint, is_device):
        """Validate endpoint (connector/device) appears on referenced bus."""
        bus = self.bus_registry.get(target)
        if not bus:
            entity_type = "DEVICE" if is_device else "CONNECTOR"
            logging.error(f"[{entity_type}] {endpoint} is not connected to {target} as indicated")
            return

        is_connected = bus.device_exists(endpoint) if is_device else bus.connector_exists(endpoint)

        if not is_connected:
            entity_type = "DEVICE" if is_device else "CONNECTOR"
            logging.error(f"[{entity_type}] {endpoint} is not connected to {target} as indicated")

    def _validate_connector_bus_links(self):
        """Validate all connector-to-bus links."""
        for connector_type, connectors in self.connectors.items():
            if connector_type in CONTROLLER_EXCEPTIONS:
                continue

            for connector in connectors:
                if connector_type == "MemorySubsystems" and "Slots" in connector:
                    for slot in connector.get("Slots", []):
                        slot_identifier = slot.get("Identifier")
                        for element in slot.get("ConnectedBuses", []):
                            bus_identifier = element.get("Identifier")
                            if bus_identifier and slot_identifier:
                                self.traverse_buses(bus_identifier, slot_identifier, False)
                    continue

                connector_identifier = connector.get("Identifier")
                for element in connector.get("ConnectedBuses", []):
                    bus_identifier = element.get("Identifier")
                    if bus_identifier and connector_identifier:
                        self.traverse_buses(bus_identifier, connector_identifier, False)

    def _validate_device_bus_links(self):
        """Validate all device-to-bus links."""
        for device in self.devices:
            device_identifier = device.get("Identifier")
            for element in device.get("ConnectedBuses", []):
                bus_identifier = element.get("Identifier")
                if bus_identifier and device_identifier:
                    self.traverse_buses(bus_identifier, device_identifier, True)

    def validate_rest(self):
        """Validate component connections and tree completeness."""
        self._validate_connector_bus_links()
        self._validate_device_bus_links()

        identifiers_in_tree = {node.name for node in PreOrderIter(self.root)}
        for _, buses in self.buses.items():
            for bus in buses:
                bus_identifier = bus.get("Identifier")
                if bus_identifier and bus_identifier not in identifiers_in_tree:
                    logging.warning(f"[BUS] {bus_identifier} is not connected to main tree - no validation "
                                    f"on this one has been executed")

    def join_fpga(self):
        """Attach FPGA nodes to tree."""
        identifiers_in_tree = {node.name for node in PreOrderIter(self.root)}
        for device in self.devices:
            if device.get("Type") == "FPGA" and device.get("Identifier"):
                device_node = Node(device.get("Identifier"), parent=self.root)
                for bus_connection in device.get("ConnectedBuses", []):
                    bus_identifier = bus_connection.get("Identifier")
                    if bus_identifier and bus_identifier not in identifiers_in_tree:
                        bus_node = Node(bus_identifier, parent=device_node)
                        self.add_connectors(bus_node, bus_identifier)

    def join_pcie_for_socs(self):
        """Attach PCIe nodes from SOC connectors."""
        if "SOCs" in self.connectors:
            for soc in self.connectors.get("SOCs", []):
                soc_identifier = soc.get("Identifier")
                if not soc_identifier:
                    continue
                soc_node = Node(soc_identifier, parent=self.root)
                for bus in soc.get("ConnectedBuses", []):
                    if bus.get("Type") == "PCIE" and bus.get("Identifier"):
                        bus_identifier = bus.get("Identifier")
                        pcie_node = Node(bus_identifier, parent=soc_node)
                        self.add_connectors(pcie_node, bus_identifier)
        else:
            logging.warning(f"[CONNECTOR] no SOCs in the file.")

    def search_all(self):
        """Search and process all buses (non-HPM mode)."""
        for _, buses in self.buses.items():
            for bus in buses:
                bus_identifier = bus.get("Identifier")
                if not bus_identifier:
                    continue
                bus_node = Node(bus_identifier, parent=self.root)
                self.add_connectors(bus_node, bus_identifier)

    def build_tree(self):
        """Build component hierarchy tree."""
        component_class = self.json_data.get("Component", {}).get("ComponentClass")
        if component_class == "HPM":
            logging.debug("Constructing tree for HPM component.")
            self.root = Node("HPM")
            logging.debug("Adding SCI nodes to the tree.")
            self.find_sci(self.json_data)
            logging.debug("Joining FPGA nodes to the tree.")
            self.join_fpga()
            logging.debug("Joining PCIE nodes for SOCs to the tree.")
            self.join_pcie_for_socs()
        else:
            logging.debug("Constructing tree for non-HPM component.")
            self.root = Node("root")
            self.search_all()

        return self.root
