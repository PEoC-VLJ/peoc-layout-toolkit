"""Benchmark correlation and error validation against measured IC-CAP device data."""
from __future__ import annotations
import math
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Tuple

from klayout_power_switch_extractor.core.models import BenchmarkComparison
from klayout_power_switch_extractor.resistance.mdm_parser import read_mdm, closest


def _parse_si_dimension(val_str: str, default_um: float = 5.0) -> float:
    """Parse dimension string like '5.000u' or '130.0n' into micrometers."""
    s = str(val_str).strip()
    match = re.match(r"^([+\-]?(?:\d+(?:\.\d*)?|\.\d+))([a-zA-Z]*)$", s)
    if not match:
        return default_um
    val, unit = float(match.group(1)), match.group(2).lower()
    if unit in ("u", "um"):
        return val
    elif unit in ("n", "nm"):
        return val * 1e-3
    elif unit in ("m",):
        return val * 1e6
    return val


def compare_benchmark_ron(
    measured_mdm_path: Path | str,
    r_extracted_ohm: float,
    vgs_target: float,
    vds_target: float,
    device_id: str = "S542_1",
    relative_tolerance: float = 0.05,
    drawn_w_um: Optional[float] = None,
    drawn_l_um: Optional[float] = None,
    normalize_by_width: bool = False,
) -> BenchmarkComparison:
    """Compare extracted RON against measured reference point from IC-CAP MDM dataset.
    
    If normalize_by_width is True and drawn_w_um is specified, normalizes extracted resistance
    to the measured device width (e.g. W_ref=5um in S542_1):
        R_norm = R_extracted * (drawn_w_um / W_ref)
    """
    path = Path(measured_mdm_path)
    if not path.is_file():
        raise FileNotFoundError(f"MDM measurement file not found: {path}")

    # Parse MDM DC records using package mdm_parser
    params, records = read_mdm(path)
    nearest = closest(records, vgs_target, vds_target)

    r_measured = nearest.get("r_secant_ohm")
    if r_measured is None or r_measured <= 0:
        raise ValueError(f"No valid measured secant resistance at VGS={vgs_target}, VDS={vds_target}")

    comp_extracted = r_extracted_ohm
    if normalize_by_width and drawn_w_um and drawn_w_um > 0:
        w_ref_um = _parse_si_dimension(params.get("MAIN.W", "5.000u"), default_um=5.0)
        comp_extracted = r_extracted_ohm * (drawn_w_um / w_ref_um)

    delta = comp_extracted - r_measured
    error_pct = (delta / r_measured) * 100.0
    is_ok = abs(error_pct) <= (relative_tolerance * 100.0)

    return BenchmarkComparison(
        device_id=device_id,
        vgs_V=nearest["vgs_V"],
        vds_V=nearest["vds_V"],
        r_measured_ohm=r_measured,
        r_extracted_ohm=comp_extracted,
        delta_ohm=delta,
        error_percent=error_pct,
        is_within_tolerance=is_ok,
        reference_source=str(path.name),
    )
