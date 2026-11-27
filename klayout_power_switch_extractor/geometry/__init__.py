"""Geometry processing, layout ingestion, connectivity rules, and device extraction."""
from klayout_power_switch_extractor.geometry.connectivity import (
    get_starter_rules,
    validate_connectivity_rules,
    parse_probes,
    rule_coverage,
    classify_probes,
    extract_connectivity,
    format_connectivity_report,
)
from klayout_power_switch_extractor.geometry.rasterizer import (
    grid_from_mask,
    extract_boundary_nodes,
    find_connected_islands,
    find_closest_edge_points,
    build_finger_topology,
    rasterize_region,
    generate_finger_grid_and_topology,
)
from klayout_power_switch_extractor.geometry.layer_discovery import (
    is_klayout_available,
    discover_cell_layers,
    audit_layout,
    format_audit_report,
)
from klayout_power_switch_extractor.geometry.layout_loader import (
    LayoutLoader,
    LayoutMetadata,
)
from klayout_power_switch_extractor.geometry.device_extractor import (
    DeviceExtractor,
    TransistorGeometry,
)
from klayout_power_switch_extractor.geometry.tech_generator import (
    LayerRole,
    LayerDefinition,
    TechnologyStack,
    TechnologyLayerExtractor,
    XSectionGenerator,
    AutoStackGenerator,
)
from klayout_power_switch_extractor.geometry.mesh import (
    PolygonMesh2D,
    MeshGenerator2D,
)

__all__ = [
    "get_starter_rules",
    "validate_connectivity_rules",
    "parse_probes",
    "rule_coverage",
    "classify_probes",
    "extract_connectivity",
    "format_connectivity_report",
    "grid_from_mask",
    "extract_boundary_nodes",
    "find_connected_islands",
    "find_closest_edge_points",
    "build_finger_topology",
    "rasterize_region",
    "generate_finger_grid_and_topology",
    "is_klayout_available",
    "discover_cell_layers",
    "audit_layout",
    "format_audit_report",
    "LayoutLoader",
    "LayoutMetadata",
    "DeviceExtractor",
    "TransistorGeometry",
    "LayerRole",
    "LayerDefinition",
    "TechnologyStack",
    "TechnologyLayerExtractor",
    "XSectionGenerator",
    "AutoStackGenerator",
    "PolygonMesh2D",
    "MeshGenerator2D",
]
