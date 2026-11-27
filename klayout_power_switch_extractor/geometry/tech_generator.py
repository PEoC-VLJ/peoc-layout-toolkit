"""Universal Technology Layer Profile Generator for XSection (.xs) and 2.5D AutoStack.

Interfaces with KLayout's Technology API (pya.Technology, .lyp layer properties)
and PDK profile definitions to inspect layer stacks, infer structural roles,
and emit syntactically valid KLayout XSection process recipes and 2.5D visualizer
configurations with complete headless safety.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Tuple, Union
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape as xml_escape

# Safe import of KLayout pya
try:
    import pya
except ImportError:
    try:
        import klayout.db as pya
    except ImportError:
        pya = None


class LayerRole:
    """Standardized structural role classifications for semiconductor layout layers."""
    SUBSTRATE = "substrate"
    ACTIVE = "active"
    POLY = "poly"
    CONTACT = "contact"
    METAL = "metal"
    VIA = "via"
    PASSIVATION = "passivation"
    IMPLANT = "implant"
    MARKER = "marker"
    OTHER = "other"

    ALL = {
        SUBSTRATE, ACTIVE, POLY, CONTACT, METAL,
        VIA, PASSIVATION, IMPLANT, MARKER, OTHER
    }


def normalize_color(color_str: str) -> str:
    """Normalize hex colors between '0xRRGGBB' and '#RRGGBB' formats."""
    clean = str(color_str).strip().lower()
    if clean.startswith("0x"):
        return "#" + clean[2:]
    if not clean.startswith("#"):
        return "#" + clean
    return clean


@dataclass
class LayerDefinition:
    """Physical and structural definition of a technology layout layer."""
    name: str
    layer: int
    datatype: int = 0
    role: str = LayerRole.OTHER
    z_start_um: float = 0.0
    thickness_um: float = 0.3
    color: str = "#888888"
    metal_index: Optional[int] = None
    via_index: Optional[int] = None
    description: str = ""
    visualize: bool = True

    @property
    def gds_key(self) -> str:
        """Return the 'layer/datatype' key."""
        return f"{self.layer}/{self.datatype}"

    @property
    def z_top_um(self) -> float:
        """Return the top elevation in micrometers."""
        return self.z_start_um + self.thickness_um

    @property
    def hex_color_0x(self) -> str:
        """Return color in '0xRRGGBB' format."""
        norm = normalize_color(self.color)
        return "0x" + norm.lstrip("#")


@dataclass
class TechnologyStack:
    """Ordered technological stack definition with physical elevations and roles."""
    name: str
    description: str = ""
    layers: List[LayerDefinition] = field(default_factory=list)
    substrate_thickness_um: float = 1.0
    processing_height_um: float = 20.0

    def get_layers_by_role(self, role: str) -> List[LayerDefinition]:
        """Return all layers matching a specific structural role."""
        return [ly for ly in self.layers if ly.role == role]

    def get_metal_stack(self) -> List[LayerDefinition]:
        """Return metal interconnect layers sorted from bottom to top."""
        metals = [ly for ly in self.layers if ly.role == LayerRole.METAL]
        # Sort by physical z_start_um elevation first, with metal_index as tie-breaker
        return sorted(metals, key=lambda m: (m.z_start_um, m.metal_index if m.metal_index is not None else 999))

    def get_via_stack(self) -> List[LayerDefinition]:
        """Return via transition layers sorted from bottom to top."""
        vias = [ly for ly in self.layers if ly.role == LayerRole.VIA]
        # Sort by physical z_start_um elevation first, with via_index as tie-breaker
        return sorted(vias, key=lambda v: (v.z_start_um, v.via_index if v.via_index is not None else 999))

    def get_active(self) -> Optional[LayerDefinition]:
        """Return the primary active/diffusion layer if present."""
        actives = self.get_layers_by_role(LayerRole.ACTIVE)
        return actives[0] if actives else None

    def get_poly(self) -> Optional[LayerDefinition]:
        """Return the primary polysilicon gate layer if present."""
        polys = self.get_layers_by_role(LayerRole.POLY)
        return polys[0] if polys else None

    def get_contact(self) -> Optional[LayerDefinition]:
        """Return the primary contact layer if present."""
        contacts = self.get_layers_by_role(LayerRole.CONTACT)
        return contacts[0] if contacts else None

    def get_passivation(self) -> Optional[LayerDefinition]:
        """Return the primary passivation / overglass layer if present."""
        passi = self.get_layers_by_role(LayerRole.PASSIVATION)
        return passi[0] if passi else None

    def get_layer_by_gds(self, layer: int, datatype: int = 0) -> Optional[LayerDefinition]:
        """Find a layer by its GDS layer and datatype numbers."""
        for ly in self.layers:
            if ly.layer == layer and ly.datatype == datatype:
                return ly
        return None

    def get_layer_by_name(self, name: str) -> Optional[LayerDefinition]:
        """Find a layer by name (case-insensitive substring or exact match)."""
        target = name.strip().lower()
        # Try exact match first
        for ly in self.layers:
            if ly.name.lower() == target:
                return ly
        # Try substring match
        for ly in self.layers:
            if target in ly.name.lower():
                return ly
        return None


class TechnologyLayerExtractor:
    """Inspects KLayout Technology API, .lyp files, or PDK profiles to extract layers."""

    @staticmethod
    def classify_role(name: str, kind: Optional[str] = None) -> Tuple[str, Optional[int], Optional[int]]:
        """Infer structural role, metal index, and via index from name and kind."""
        clean_name = str(name).strip().lower()

        # If kind was explicitly provided from a PDK profile, honor it
        if kind:
            k = str(kind).strip().lower()
            if k == "metal":
                idx = TechnologyLayerExtractor._extract_number(clean_name, prefix_hints=["metal", "m", "met", "tm"])
                return LayerRole.METAL, idx, None
            if k == "via":
                idx = TechnologyLayerExtractor._extract_number(clean_name, prefix_hints=["via", "v", "topvia"])
                return LayerRole.VIA, None, idx
            if k in ("active", "diffusion"):
                return LayerRole.ACTIVE, None, None
            if k in ("poly", "gate"):
                return LayerRole.POLY, None, None
            if k in ("contact", "cont"):
                return LayerRole.CONTACT, None, None
            if k in ("substrate", "well", "bulk"):
                return LayerRole.SUBSTRATE, None, None
            if k == "implant":
                return LayerRole.IMPLANT, None, None
            if k == "marker":
                return LayerRole.MARKER, None, None

        # Heuristic inference from name
        # 1. Metals (e.g. Metal1, M1, Metal5, TM1, TopMetal2)
        metal_match = re.search(r"\b(?:metal|tm|topmetal|met|m)[_]?(\d+)\b", clean_name)
        if metal_match:
            return LayerRole.METAL, int(metal_match.group(1)), None

        # 2. Vias (e.g. Via1, V1, Via4, TopVia1, VMIM)
        via_match = re.search(r"\b(?:via|topvia|v)[_]?(\d+)\b", clean_name)
        if via_match:
            return LayerRole.VIA, None, int(via_match.group(1))
        if "vmim" in clean_name or "via" in clean_name:
            return LayerRole.VIA, None, None

        # 3. Contacts
        if any(tok in clean_name for tok in ("cont", "contact", "licon", "cnt", "co")):
            return LayerRole.CONTACT, None, None

        # 4. Polysilicon / Gate
        if any(tok in clean_name for tok in ("gatpoly", "poly", "gate", "pc")):
            return LayerRole.POLY, None, None

        # 5. Active / Diffusion
        if any(tok in clean_name for tok in ("activ", "active", "diff", "diffusion", "comp", "od", "rx")):
            return LayerRole.ACTIVE, None, None

        # 6. Substrate / Wells
        if any(tok in clean_name for tok in ("substrate", "bulk", "nwell", "pwell", "well", "dnw")):
            return LayerRole.SUBSTRATE, None, None

        # 7. Passivation / Pad / Overglass
        if any(tok in clean_name for tok in ("pass", "passi", "passivation", "pad", "overglass", "nitride")):
            return LayerRole.PASSIVATION, None, None

        # 8. Implants
        if any(tok in clean_name for tok in ("nsd", "psd", "nplus", "pplus", "implant", "tap")):
            return LayerRole.IMPLANT, None, None

        return LayerRole.OTHER, None, None

    @staticmethod
    def _extract_number(text: str, prefix_hints: List[str]) -> Optional[int]:
        """Extract trailing or internal digits associated with a layer prefix."""
        for hint in prefix_hints:
            pattern = rf"{hint}[_]?(\d+)"
            m = re.search(pattern, text)
            if m:
                return int(m.group(1))
        digits = re.findall(r"\d+", text)
        return int(digits[0]) if digits else None

    @classmethod
    def parse_lyp_content(cls, xml_text: str) -> List[Dict[str, Any]]:
        """Parse layer properties XML (.lyp) and extract layer specifications."""
        layers = []
        try:
            root = ET.fromstring(xml_text)
        except Exception as exc:
            raise ValueError(f"Failed to parse .lyp XML content: {exc}") from exc

        for prop in root.findall(".//properties"):
            name_el = prop.find("name")
            source_el = prop.find("source")
            fill_el = prop.find("fill-color")
            frame_el = prop.find("frame-color")

            name = name_el.text.strip() if (name_el is not None and name_el.text) else "Unnamed"
            source = source_el.text.strip() if (source_el is not None and source_el.text) else ""

            # Source typically looks like '8/0' or '8/0@1'
            if not source:
                continue

            clean_src = source.split("@")[0].strip()
            parts = clean_src.split("/")
            if len(parts) != 2:
                continue

            try:
                gds_layer = int(parts[0])
                gds_datatype = int(parts[1])
            except ValueError:
                continue

            color = "#888888"
            if fill_el is not None and fill_el.text:
                color = normalize_color(fill_el.text)
            elif frame_el is not None and frame_el.text:
                color = normalize_color(frame_el.text)

            layers.append({
                "name": name,
                "layer": gds_layer,
                "datatype": gds_datatype,
                "color": color,
            })

        return layers

    @classmethod
    def extract_from_lyp(cls, lyp_path: Union[str, Path], tech_name: str = "Technology") -> TechnologyStack:
        """Extract a TechnologyStack from a .lyp file with nominal illustrative elevations."""
        p = Path(lyp_path)
        if not p.is_file():
            raise FileNotFoundError(f".lyp file not found: {p}")
        xml_text = p.read_text(encoding="utf-8", errors="ignore")
        raw_layers = cls.parse_lyp_content(xml_text)

        layer_defs = []
        # Assign incremental nominal Z elevations
        current_z = 0.0
        active_found = False
        poly_found = False
        contact_found = False

        for raw in raw_layers:
            name = raw["name"]
            role, m_idx, v_idx = cls.classify_role(name)

            # Determine nominal thicknesses based on structural role
            if role == LayerRole.SUBSTRATE:
                z_start = -1.0
                thick = 1.0
            elif role == LayerRole.ACTIVE:
                z_start = -0.1
                thick = 0.1
                active_found = True
            elif role == LayerRole.POLY:
                z_start = 0.0
                thick = 0.2
                poly_found = True
            elif role == LayerRole.CONTACT:
                z_start = 0.0
                thick = 0.4
                contact_found = True
                current_z = max(current_z, 0.4)
            elif role == LayerRole.METAL:
                idx = m_idx if m_idx is not None else 1
                z_start = 0.4 + (idx - 1) * 0.8
                thick = 0.35
                current_z = max(current_z, z_start + thick)
            elif role == LayerRole.VIA:
                idx = v_idx if v_idx is not None else 1
                z_start = 0.4 + 0.35 + (idx - 1) * 0.8
                thick = 0.45
                current_z = max(current_z, z_start + thick)
            elif role == LayerRole.PASSIVATION:
                z_start = current_z
                thick = 0.8
            else:
                z_start = 0.0
                thick = 0.1

            layer_defs.append(LayerDefinition(
                name=name,
                layer=raw["layer"],
                datatype=raw["datatype"],
                role=role,
                z_start_um=round(z_start, 3),
                thickness_um=round(thick, 3),
                color=raw["color"],
                metal_index=m_idx,
                via_index=v_idx,
            ))

        return TechnologyStack(
            name=tech_name,
            description=f"Extracted from {p.name}",
            layers=layer_defs,
            processing_height_um=max(20.0, current_z + 5.0)
        )

    @classmethod
    def extract_from_profile_dict(cls, doc: Dict[str, Any]) -> TechnologyStack:
        """Extract a TechnologyStack from a validated PDK profile dictionary."""
        tech_name = str(doc.get("technology", doc.get("profile_id", "PDK Technology")))
        desc = str(doc.get("description", ""))
        layers_map = doc.get("layers", {})

        layer_defs: List[LayerDefinition] = []
        max_z = 0.0

        for key, info in layers_map.items():
            if not isinstance(info, dict):
                continue
            parts = key.split("/")
            if len(parts) != 2:
                continue
            try:
                gds_layer = int(parts[0])
                gds_datatype = int(parts[1])
            except ValueError:
                continue

            name = str(info.get("name", key))
            kind = str(info.get("kind", "")).lower()

            try:
                z_start = float(info.get("z_start_um", 0.0))
                thick = float(info.get("height_um", float(info.get("z_top_um", z_start)) - z_start))
            except (ValueError, TypeError):
                z_start = 0.0
                thick = 0.3

            color = normalize_color(str(info.get("color", "0x888888")))
            visualize = bool(info.get("visualize", True))

            role, m_idx, v_idx = cls.classify_role(name, kind=kind)

            layer_defs.append(LayerDefinition(
                name=name,
                layer=gds_layer,
                datatype=gds_datatype,
                role=role,
                z_start_um=round(z_start, 3),
                thickness_um=round(thick, 3),
                color=color,
                metal_index=m_idx,
                via_index=v_idx,
                visualize=visualize,
            ))
            max_z = max(max_z, z_start + thick)

        return TechnologyStack(
            name=tech_name,
            description=desc,
            layers=layer_defs,
            processing_height_um=max(20.0, round(max_z + 5.0, 1))
        )

    @classmethod
    def extract_from_profile_file(cls, path: Union[str, Path]) -> TechnologyStack:
        """Extract a TechnologyStack from a PDK profile JSON file."""
        p = Path(path)
        if not p.is_file():
            raise FileNotFoundError(f"PDK profile file not found: {p}")
        doc = json.loads(p.read_text(encoding="utf-8"))
        return cls.extract_from_profile_dict(doc)

    @classmethod
    def extract_from_pya_technology(cls, tech_obj: Any) -> TechnologyStack:
        """Extract layer stack from a KLayout pya.Technology object."""
        tech_name = getattr(tech_obj, "name", "KLayout Technology")
        desc = getattr(tech_obj, "description", "")

        lyp_file = getattr(tech_obj, "layer_properties_file", None)
        if lyp_file:
            lyp_path = Path(lyp_file)
            if not lyp_path.is_file() and hasattr(tech_obj, "base_path"):
                base = Path(tech_obj.base_path())
                candidate = base / lyp_file
                if candidate.is_file():
                    lyp_path = candidate

            if lyp_path.is_file():
                stack = cls.extract_from_lyp(lyp_path, tech_name=tech_name)
                stack.description = desc or stack.description
                return stack

        # Fallback if no .lyp file attached: return an empty or starter stack
        return TechnologyStack(name=tech_name, description=desc, layers=[])

    @classmethod
    def get_installed_technologies(cls) -> List[Dict[str, Any]]:
        """Query installed KLayout technologies safely with headless fallback."""
        results = []
        if pya is not None and hasattr(pya, "Technology"):
            try:
                tech_names = pya.Technology.technology_names()
                for name in tech_names:
                    t = pya.Technology.technology_by_name(name)
                    results.append({
                        "name": str(name),
                        "description": str(getattr(t, "description", name)),
                        "source": "pya.Technology",
                        "object": t,
                    })
            except Exception:
                pass
        return results

    @classmethod
    def extract(cls, source: Union[str, Path, Dict[str, Any], Any]) -> TechnologyStack:
        """Polymorphic entry point to extract a TechnologyStack from any supported source."""
        # 1. Direct dictionary
        if isinstance(source, dict):
            return cls.extract_from_profile_dict(source)

        # 2. Path or filename
        if isinstance(source, (str, Path)):
            p = Path(source)
            if p.is_file():
                if p.suffix.lower() == ".json":
                    return cls.extract_from_profile_file(p)
                if p.suffix.lower() == ".lyp":
                    return cls.extract_from_lyp(p, tech_name=p.stem)

            # Check if source matches an installed KLayout Technology name
            if pya is not None and hasattr(pya, "Technology"):
                try:
                    t = pya.Technology.technology_by_name(str(source))
                    if t is not None:
                        return cls.extract_from_pya_technology(t)
                except Exception:
                    pass

            # Check if source is a known bundled profile ID
            try:
                from klayout_power_switch_extractor.profiles.manager import ProfileStore
                store = ProfileStore(p.parent if p.is_dir() else Path(__file__).parent.parent / "profiles" / "data")
                candidate_file = store.path(str(source))
                if candidate_file.is_file():
                    return cls.extract_from_profile_file(candidate_file)
            except Exception:
                pass

        # 3. KLayout pya.Technology object
        if hasattr(source, "name") and (hasattr(source, "layer_properties_file") or hasattr(source, "base_path")):
            return cls.extract_from_pya_technology(source)

        raise ValueError(f"Unable to extract technology stack from source: {source}")


class XSectionGenerator:
    """Emits syntactically valid KLayout XSection process recipes (.xs)."""

    @classmethod
    def generate(cls, stack: TechnologyStack) -> str:
        """Emit a conservative, *illustrative* XSection geometry recipe.

        GDS layer mappings and arbitrary Z heights are NOT a process recipe.
        This view models sequential rectangular growth only. For physical
        BEOL/device sections use a foundry-qualified .xs (e.g. IHP upstream).
        """
        allowed = {LayerRole.ACTIVE, LayerRole.POLY, LayerRole.CONTACT,
                   LayerRole.METAL, LayerRole.VIA, LayerRole.PASSIVATION}
        drawn = sorted((x for x in stack.layers if x.visualize and x.role in allowed
                        and math.isfinite(x.thickness_um) and x.thickness_um > 0),
                       key=lambda x: (x.z_start_um, x.layer, x.datatype))
        if not drawn:
            raise ValueError("No physical, visible layers found for illustrative XSection")
        if len({x.gds_key for x in drawn}) != len(drawn):
            raise ValueError("Duplicate GDS layer/datatype in XSection profile")
        lines = [
            "# PEoC GENERATED ILLUSTRATIVE XSECTION — NOT A FOUNDRY PROCESS RECIPE",
            "# Layer geometries are schematic vertical extrusions, not a validated",
            "# FEOL/BEOL build. For verified cross-sections load an upstream PDK .xs.",
            "# All dimensions in micrometers. The requested absolute Z positions",
            "# may not be reproduced by sequential material growth.",
            "# Source technology: " + stack.name.replace("\n", " "),
            "depth(1.0)",
            "height(" + format(max(5.0, max(x.z_top_um for x in drawn) + 2.0), ".4f") + ")",
            "substrate = bulk",
            'output("300/0", substrate)',
            "",
        ]
        for i, x in enumerate(drawn):
            mask_id = f"drawing_{i}"
            mat_id = f"material_{i}"
            lines.extend([
                f"# {x.name.replace(chr(10), ' ')} [{x.gds_key}] "
                f"role={x.role} requested_z={x.z_start_um:.4f} um",
                f'{mask_id} = layer("{x.gds_key}")',
                f"{mat_id} = mask({mask_id}).grow({x.thickness_um:.6f})",
                f'output("{400 + i}/0", {mat_id})',
                "",
            ])
        lines.extend([
            "# NOTE: sequential mask growth does NOT model etch, CMP, interlayer",
            "# dielectric, contact formation or diffusion physics. Use a PDK recipe.",
            "",
        ])
        return "\n".join(lines)

    @classmethod
    def write_file(cls, stack: TechnologyStack, output_path: Union[str, Path]) -> Path:
        """Generate and save the XSection recipe to disk."""
        dest = Path(output_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        content = cls.generate(stack)
        dest.write_text(content, encoding="utf-8")
        return dest


class AutoStackGenerator:
    """Emits KLayout 2.5D View scripts and structured layer table configurations."""

    @classmethod
    def generate_25d_script(cls, stack: TechnologyStack) -> str:
        """Emit a native KLayout 2.5D View script (.lym or .rb)."""
        lines = []
        lines.append("# " + "=" * 68)
        lines.append(f"# KLayout 2.5D View Script: {stack.name}")
        lines.append("# Auto-generated by klayout-power-switch-extractor")
        lines.append("# " + "=" * 68)
        lines.append("")

        # Order layers vertically by z_start_um
        sorted_layers = sorted(stack.layers, key=lambda l: (l.z_start_um, l.thickness_um))

        # Group by role
        by_role: Dict[str, List[LayerDefinition]] = {}
        for ly in sorted_layers:
            if not ly.visualize:
                continue
            by_role.setdefault(ly.role, []).append(ly)

        role_order = [
            LayerRole.SUBSTRATE,
            LayerRole.ACTIVE,
            LayerRole.IMPLANT,
            LayerRole.POLY,
            LayerRole.CONTACT,
            LayerRole.METAL,
            LayerRole.VIA,
            LayerRole.PASSIVATION,
            LayerRole.OTHER,
        ]

        for r in role_order:
            layer_group = by_role.get(r, [])
            if not layer_group:
                continue
            lines.append(f"# {r.capitalize()} Layers")
            for ly in layer_group:
                # z(input(L, D), zstart: Z.um, height: H.um, name: "Name")
                name_clean = ly.name.replace('"', '\\"')
                lines.append(
                    f"z(input({ly.layer}, {ly.datatype}), "
                    f"zstart: {ly.z_start_um:.3f}.um, "
                    f"height: {ly.thickness_um:.3f}.um, "
                    f"name: \"{name_clean}\")"
                )
            lines.append("")

        return "\n".join(lines)

    @classmethod
    def generate_layer_table(cls, stack: TechnologyStack) -> List[Dict[str, Any]]:
        """Generate a layer table list compatible with 2.5D visualizers and stack_specs."""
        table = []
        for ly in sorted(stack.layers, key=lambda l: (l.z_start_um, l.thickness_um)):
            if not ly.visualize:
                continue
            table.append({
                "key": ly.gds_key,
                "name": ly.name,
                "gds_layer": ly.layer,
                "gds_datatype": ly.datatype,
                "role": ly.role,
                "kind": ly.role,
                "z_start_um": ly.z_start_um,
                "height_um": ly.thickness_um,
                "z_top_um": round(ly.z_top_um, 3),
                "color": ly.color,
                "hex_color": ly.hex_color_0x,
            })
        return table

    @classmethod
    def generate_json_config(cls, stack: TechnologyStack) -> str:
        """Format the layer stack into a structured JSON configuration string."""
        doc = {
            "technology": stack.name,
            "description": stack.description,
            "generator": "klayout-power-switch-extractor",
            "substrate_thickness_um": stack.substrate_thickness_um,
            "processing_height_um": stack.processing_height_um,
            "layers": cls.generate_layer_table(stack),
        }
        return json.dumps(doc, indent=2)

    @classmethod
    def write_25d_script(cls, stack: TechnologyStack, output_path: Union[str, Path]) -> Path:
        """Generate and save the 2.5D View script to disk, formatting as non-menu .lym XML or raw script."""
        dest = Path(output_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dsl_content = cls.generate_25d_script(stack)
        if dest.suffix.lower() == ".lym":
            content = (
                '<?xml version="1.0" encoding="utf-8"?>\n'
                '<klayout-macro>\n'
                f' <description>AutoStack 2.5D: {xml_escape(stack.name)}</description>\n'
                ' <version/>\n <category>d25</category>\n <prolog/>\n <epilog/>\n <doc/>\n'
                ' <autorun>false</autorun>\n <autorun-early>false</autorun-early>\n'
                ' <priority>0</priority>\n <shortcut/>\n'
                ' <show-in-menu>false</show-in-menu>\n'
                ' <group-name>AutoStack</group-name>\n'
                ' <menu-path/>\n <interpreter>dsl</interpreter>\n'
                ' <dsl-interpreter-name>d25-dsl-xml</dsl-interpreter-name>\n'
                f' <text>{xml_escape(dsl_content)}</text>\n'
                '</klayout-macro>\n'
            )
        else:
            content = dsl_content
        dest.write_text(content, encoding="utf-8")
        return dest

    @classmethod
    def write_json_config(cls, stack: TechnologyStack, output_path: Union[str, Path]) -> Path:
        """Generate and save the AutoStack JSON configuration to disk."""
        dest = Path(output_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        content = cls.generate_json_config(stack)
        dest.write_text(content, encoding="utf-8")
        return dest
