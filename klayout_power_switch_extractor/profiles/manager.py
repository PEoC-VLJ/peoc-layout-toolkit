"""Dynamic PDK Profile Manager for multi-technology support (IHP, GF180, Sky130)."""
from __future__ import annotations
import copy
import json
import math
from pathlib import Path
import re
import shutil
from typing import Any, Dict, List, Optional

LAYER_ID = re.compile(r"^\d+/\d+$")
SLUG = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$")


def validate_profile(profile: Dict[str, Any]) -> Dict[str, Any]:
    """Validate schema compliance for a technology profile dictionary."""
    if not isinstance(profile, dict):
        raise ValueError("Profile must be a JSON dictionary.")
    if profile.get("z_unit") != "um":
        raise ValueError("Profile must specify z_unit='um'.")
    layers = profile.get("layers")
    if not isinstance(layers, dict) or not layers:
        raise ValueError("Profile must define a non-empty 'layers' mapping.")

    for key, cfg in layers.items():
        if not LAYER_ID.fullmatch(key):
            raise ValueError(f"Invalid Layer ID format (expected 'layer/datatype'): {key}")
        if not isinstance(cfg, dict) or not all(k in cfg for k in ("name", "kind", "z_start_um", "color")):
            raise ValueError(f"Incomplete layer configuration for {key}: must contain name, kind, z_start_um, color.")
        if not ("height_um" in cfg or "z_top_um" in cfg):
            raise ValueError(f"Missing height_um/z_top_um specification for {key}.")
        for field in ("z_start_um", "height_um", "z_top_um"):
            if field in cfg and not math.isfinite(float(cfg[field])):
                raise ValueError(f"Non-finite value for {field} in {key}.")
        if cfg.get("height_um") is not None and float(cfg["height_um"]) <= 0:
            raise ValueError(f"height_um must be positive for {key}.")
        if "z_top_um" in cfg and float(cfg["z_top_um"]) <= float(cfg["z_start_um"]):
            raise ValueError(f"z_top_um must exceed z_start_um for {key}.")
        color = str(cfg["color"])
        if not re.fullmatch(r"0x[0-9a-fA-F]{6}", color):
            raise ValueError(f"Invalid hex color format for {key}: {color}")

    return profile


class ProfileStore:
    """Manages reading, writing, and cloning technology configuration profiles."""

    def __init__(self, directory: Path | str, seed_dir: Optional[Path | str] = None):
        self.directory = Path(directory)
        self.seed_dir = Path(seed_dir) if seed_dir else Path(__file__).parent / "data"
        self.directory.mkdir(parents=True, exist_ok=True)
        self.seed()

    def seed(self) -> None:
        """Seed bundled PDK technology profiles if not already present."""
        if self.seed_dir.is_dir():
            for src in self.seed_dir.glob("*.json"):
                target = self.directory / src.name
                if not target.exists():
                    doc = json.loads(src.read_text(encoding="utf-8"))
                    self.save(src.stem, doc, allow_new=True)

    def path(self, profile_id: str) -> Path:
        slug = str(profile_id).strip()
        if not SLUG.fullmatch(slug) or slug in (".", ".."):
            raise ValueError(f"Invalid profile identifier: {profile_id}")
        return self.directory / f"{slug}.json"

    def list(self) -> List[Dict[str, Any]]:
        results = []
        for entry in sorted(self.directory.glob("*.json")):
            try:
                prof = validate_profile(json.loads(entry.read_text(encoding="utf-8")))
                results.append({
                    "key": entry.stem,
                    "technology": str(prof.get("technology", entry.stem)),
                    "display": f"{prof.get('technology', entry.stem)} · {entry.stem}",
                    "valid": True,
                    "path": str(entry),
                    "reason": "",
                })
            except Exception as exc:
                results.append({
                    "key": entry.stem,
                    "technology": "UNKNOWN",
                    "display": f"[INVALID] {entry.stem}",
                    "valid": False,
                    "path": str(entry),
                    "reason": str(exc),
                })
        return results

    def load(self, profile_id: str) -> Dict[str, Any]:
        target = self.path(profile_id)
        if not target.is_file():
            raise FileNotFoundError(f"Technology profile not found: {target}")
        data = json.loads(target.read_text(encoding="utf-8"))
        return validate_profile(data)

    def save(self, profile_id: str, profile_data: Dict[str, Any], allow_new: bool = False) -> Path:
        target = self.path(profile_id)
        validate_profile(profile_data)
        if not allow_new and not target.is_file():
            raise FileNotFoundError(f"Cannot overwrite non-existent profile {target} without allow_new=True.")

        payload = copy.deepcopy(profile_data)
        payload["profile_id"] = str(payload.get("profile_id") or profile_id)
        if not str(payload.get("technology", "")).strip():
            raise ValueError("Technology name must be non-empty.")

        content = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
        tmp = target.with_suffix(".json.tmp")
        tmp.write_text(content, encoding="utf-8")
        try:
            if target.exists():
                shutil.copy2(target, target.with_suffix(".json.bak"))
            tmp.replace(target)
        finally:
            if tmp.exists():
                tmp.unlink()
        return target
