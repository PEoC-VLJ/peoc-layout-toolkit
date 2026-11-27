"""Physical layer boolean operations and power switch device/net extraction."""
from __future__ import annotations
from dataclasses import dataclass, field
import math
from typing import Any, Dict, List, Optional, Set, Tuple

try:
    import pya
except ImportError:
    try:
        import klayout.db as pya
    except ImportError:
        pya = None  # type: ignore

from klayout_power_switch_extractor.geometry.layout_loader import LayoutLoader


@dataclass
class TransistorGeometry:
    """Geometric and electrical parameters extracted from layout."""
    cell_name: str
    technology: str
    channel_area_um2: float
    active_area_um2: float
    finger_count: int
    drawn_width_um: float
    drawn_length_um: float
    source_islands_count: int
    drain_islands_count: int
    contacts_source_count: int
    contacts_drain_count: int
    contacts_gate_count: int
    source_metal_area_um2: float
    drain_metal_area_um2: float
    probe_points: Dict[str, Tuple[float, float]] = field(default_factory=dict)
    summary: List[str] = field(default_factory=list)


class DeviceExtractor:
    """Extracts power switch device geometries, terminals, and nets using PDK profile definitions."""

    def __init__(self, loader: LayoutLoader, profile: Dict[str, Any]):
        if pya is None:
            raise RuntimeError("KLayout pya API is required for DeviceExtractor.")
        self.loader = loader
        self.profile = profile
        self.dbu = loader.dbu
        self.layers_cfg = profile.get("layers", {})
        self.tech_name = str(profile.get("technology", "UNKNOWN"))

    def _resolve_layer_by_kind(self, kind: str) -> Optional[Tuple[int, int]]:
        """Find the layer/datatype tuple for a given layer kind from the profile."""
        for key, details in self.layers_cfg.items():
            if str(details.get("kind", "")).lower() == kind.lower():
                layer, dt = map(int, key.split("/"))
                return layer, dt
        return None

    def _get_region_by_kind(self, cell: pya.Cell, kind: str) -> pya.Region:
        pair = self._resolve_layer_by_kind(kind)
        if pair is None:
            return pya.Region()
        return self.loader.get_region(cell, pair[0], pair[1])

    def _get_region_by_layer_str(self, cell: pya.Cell, layer_str: str) -> pya.Region:
        layer, dt = map(int, layer_str.split("/"))
        return self.loader.get_region(cell, layer, dt)

    def extract_switch(self, cell_name: Optional[str] = None) -> TransistorGeometry:
        """Extract multi-finger power switch device parameters and net connectivity."""
        cell = self.loader.get_cell(cell_name)

        # 1. Fetch key physical regions from profile definitions
        active_reg = self._get_region_by_kind(cell, "active")
        poly_reg = self._get_region_by_kind(cell, "poly")
        contact_reg = self._get_region_by_kind(cell, "contact")
        metal1_reg = self._get_region_by_kind(cell, "metal")

        if active_reg.is_empty():
            raise ValueError(f"No active layer geometry found in cell '{cell.name}' using profile {self.tech_name}.")
        if poly_reg.is_empty():
            raise ValueError(f"No gate poly geometry found in cell '{cell.name}' using profile {self.tech_name}.")

        # 2. Boolean intersections: Channel & Diffusion
        # Channel = Active & Poly
        channel_reg = active_reg & poly_reg
        # Diffusion = Active - Poly
        diffusion_reg = active_reg - poly_reg

        channel_area_um2 = float(channel_reg.area()) * (self.dbu ** 2)
        active_area_um2 = float(active_reg.area()) * (self.dbu ** 2)

        # Decompose channel fingers
        channel_polygons = [pya.Region(poly) for poly in channel_reg.each()]
        finger_count = len(channel_polygons) if channel_polygons else 1

        # Calculate approximate drawn W and L from channel bounding boxes
        total_w_um = 0.0
        avg_l_um = 0.0
        if channel_polygons:
            l_sum = 0.0
            w_sum = 0.0
            for finger in channel_polygons:
                box = finger.bbox()
                dx = (box.right - box.left) * self.dbu
                dy = (box.top - box.bottom) * self.dbu
                length = min(dx, dy)
                width = max(dx, dy)
                l_sum += length
                w_sum += width
            avg_l_um = l_sum / len(channel_polygons)
            total_w_um = w_sum
        elif not channel_reg.is_empty():
            box = channel_reg.bbox()
            dx = (box.right - box.left) * self.dbu
            dy = (box.top - box.bottom) * self.dbu
            avg_l_um = min(dx, dy)
            total_w_um = max(dx, dy)

        # 3. Contact decomposition
        gate_contacts_reg = contact_reg & poly_reg
        sd_contacts_reg = contact_reg & diffusion_reg

        contacts_gate_count = len(list(gate_contacts_reg.each()))

        # 4. Diffusion island segmentation (alternating Source and Drain)
        diffusion_polygons = [pya.Region(poly) for poly in diffusion_reg.each()]
        # Sort left-to-right by centroid
        diffusion_polygons.sort(key=lambda r: r.bbox().center().x)

        source_islands: List[pya.Region] = []
        drain_islands: List[pya.Region] = []
        contacts_source_count = 0
        contacts_drain_count = 0

        for i, island in enumerate(diffusion_polygons):
            island_contacts = sd_contacts_reg & island
            cnt = len(list(island_contacts.each()))
            if i % 2 == 1:  # Odd = Source (e.g. D-S-D topology)
                source_islands.append(island)
                contacts_source_count += cnt
            else:  # Even = Drain
                drain_islands.append(island)
                contacts_drain_count += cnt

        # 5. Metal routing area connected to Source and Drain
        source_metal_area_um2 = 0.0
        drain_metal_area_um2 = 0.0
        if not metal1_reg.is_empty():
            source_contacts_union = pya.Region()
            for island in source_islands:
                source_contacts_union += (contact_reg & island)
            drain_contacts_union = pya.Region()
            for island in drain_islands:
                drain_contacts_union += (contact_reg & island)

            source_m1 = metal1_reg.interacting(source_contacts_union)
            drain_m1 = metal1_reg.interacting(drain_contacts_union)

            source_metal_area_um2 = float(source_m1.area()) * (self.dbu ** 2)
            drain_metal_area_um2 = float(drain_m1.area()) * (self.dbu ** 2)

        # 6. Probe terminal detection
        probe_points: Dict[str, Tuple[float, float]] = {}
        if drain_islands:
            d_box = drain_islands[0].bbox()
            probe_points["DRAIN"] = (d_box.center().x * self.dbu, d_box.center().y * self.dbu)
        if source_islands:
            s_box = source_islands[0].bbox()
            probe_points["SOURCE"] = (s_box.center().x * self.dbu, s_box.center().y * self.dbu)
        if not poly_reg.is_empty():
            g_box = poly_reg.bbox()
            probe_points["GATE"] = (g_box.center().x * self.dbu, g_box.center().y * self.dbu)

        summary = [
            f"Cell: {cell.name} (PDK: {self.tech_name})",
            f"Fingers: {finger_count}, Drawn W={total_w_um:.3f} um, L={avg_l_um:.3f} um",
            f"Channel Area: {channel_area_um2:.4f} um2, Active Area: {active_area_um2:.4f} um2",
            f"Diffusion Islands: {len(source_islands)} Source / {len(drain_islands)} Drain",
            f"Contacts: {contacts_source_count} Source, {contacts_drain_count} Drain, {contacts_gate_count} Gate",
        ]

        return TransistorGeometry(
            cell_name=cell.name,
            technology=self.tech_name,
            channel_area_um2=channel_area_um2,
            active_area_um2=active_area_um2,
            finger_count=finger_count,
            drawn_width_um=total_w_um,
            drawn_length_um=avg_l_um,
            source_islands_count=len(source_islands),
            drain_islands_count=len(drain_islands),
            contacts_source_count=contacts_source_count,
            contacts_drain_count=contacts_drain_count,
            contacts_gate_count=contacts_gate_count,
            source_metal_area_um2=source_metal_area_um2,
            drain_metal_area_um2=drain_metal_area_um2,
            probe_points=probe_points,
            summary=summary,
        )
