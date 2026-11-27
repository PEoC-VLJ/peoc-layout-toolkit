"""Standalone parser for IC-CAP MDM DC measurement files."""
from __future__ import annotations
import math
from pathlib import Path
import re
from typing import Any, Dict, List, Tuple

NUM = re.compile(r"^[+\-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+\-]?\d+)?$")


def read_mdm(path: Path) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
    """Parse IC-CAP MDM dataset extracting device metadata and DC bias/current records."""
    records: List[Dict[str, Any]] = []
    params: Dict[str, str] = {}
    db: Dict[str, Any] | None = None

    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        s = raw.strip()
        if s.startswith("MAIN.") and '"' in s:
            k, val = s.split('"', 1)
            params[k.strip()] = val.split('"', 1)[0]
        if s == "BEGIN_DB":
            db = {"vg": None, "vb": None, "vs": None}
            continue
        if s == "END_DB":
            db = None
            continue
        if db is None:
            continue
        if s.startswith("ICCAP_VAR"):
            vals = s.split()
            if len(vals) >= 3 and vals[1] in db:
                db[vals[1]] = float(vals[2])
            continue
        if s.startswith("#") or not s:
            continue
        fields = s.split()
        if len(fields) >= 5 and all(NUM.fullmatch(f) for f in fields[:5]):
            if db["vg"] is None or db["vs"] is None or db["vb"] is None:
                raise ValueError("MDM BEGIN_DB missing Vg/Vs/Vb metadata")
            vd, id_, ig, ib, is_ = map(float, fields[:5])
            vds = vd - db["vs"]
            vgs = db["vg"] - db["vs"]
            records.append({
                "vgs_V": vgs,
                "vds_V": vds,
                "vbs_V": db["vb"] - db["vs"],
                "id_A": id_,
                "ig_A": ig,
                "ib_A": ib,
                "is_A": is_,
                "r_secant_ohm": vds / id_ if vds > 0 and id_ > 0 else None,
            })

    if not records:
        raise ValueError("No measured DC samples found in MDM")
    return params, records


def closest(records: List[Dict[str, Any]], vgs: float, vds: float) -> Dict[str, Any]:
    """Find the nearest sampled operating point in records without interpolating."""
    if not records:
        raise ValueError("Cannot find closest point in empty records list.")
    return min(records, key=lambda r: (r["vgs_V"] - vgs) ** 2 + (r["vds_V"] - vds) ** 2)
