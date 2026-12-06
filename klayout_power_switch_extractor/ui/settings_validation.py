"""Side-effect-free validation helpers for saved analysis settings (rc6 configuration hardening; no pya import).

Used by ui/probe_tool.ProbeToolDialog._config_problems. Every helper appends a human-readable problem instead of
raising; nothing here changes the registry, the dialog or any file. A profile referenced by a settings file but not yet
registered is STAGED (read once, validated, digest-checked) and only committed after the whole file has been validated."""
from __future__ import annotations

import math
from pathlib import Path


def finite_number(v):
    """float(v) for a real JSON number that is finite and representable; None otherwise (bool, text, NaN, inf, or an
    integer too large for a float, e.g. 10**400). Never raises."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    try:
        f = float(v)
    except (OverflowError, ValueError):
        return None
    return f if math.isfinite(f) else None


def check_number(P, v, lo, hi, what):
    f = finite_number(v)
    if f is None:
        P.append(f'{what}: must be a finite number (got {v!r:.60})'); return None
    if not float(lo) <= f <= float(hi):
        P.append(f'{what}: {f:g} outside the allowed range {float(lo):g}..{float(hi):g} (not clamped)'); return None
    return f


def check_index(P, v, count, what):
    if isinstance(v, bool) or not isinstance(v, int) or not 0 <= v < int(count):
        P.append(f'{what}: must be an index 0..{int(count) - 1} (got {v!r:.60})'); return None
    return v


def check_int_range(P, v, lo, hi, what):
    if isinstance(v, bool) or not isinstance(v, int) or not int(lo) <= v <= int(hi):
        P.append(f'{what}: integer {int(lo)}..{int(hi)} required (got {v!r:.60})'); return None
    return v


def check_flag(P, v, what):
    if not isinstance(v, bool):
        P.append(f'{what}: must be true or false (got {v!r:.60})'); return None
    return v


def source_problems(src):
    """Type checks of the optional 'source' block (path, sha256, cell, unsaved_edits, geometry_snapshot)."""
    P = []
    if src is None:
        return P
    if not isinstance(src, dict):
        return ['source: must be an object or null']
    for key in ('path', 'sha256', 'cell', 'geometry_snapshot'):
        v = src.get(key)
        if v is not None and not isinstance(v, str):
            P.append(f'source.{key}: must be text or null (got {type(v).__name__})')
    for key in ('sha256', 'geometry_snapshot'):
        v = src.get(key)
        if isinstance(v, str) and not (len(v) == 64 and all(c in '0123456789abcdef' for c in v)):
            P.append(f'source.{key}: must be a 64-character lowercase hex digest')
    v = src.get('unsaved_edits')
    if v is not None and not isinstance(v, bool):
        P.append('source.unsaved_edits: must be true, false or null')
    return P


def stage_profile(specs, pr, registry):
    """Find the settings file's profile among the registered specs, or STAGE an unregistered file without side effects
    (registry.stage_file: validated and build-checked, not registered). Returns (spec or None, staged entry or None,
    problems). The caller registers the staged entry only after the whole settings file has been validated."""
    if not isinstance(pr, dict):
        return None, None, ['profile: must be an object']
    dg, vs, path = pr.get('digest'), pr.get('value_set'), pr.get('path')
    if not (isinstance(dg, str) and isinstance(vs, str)):
        return None, None, ['profile: digest and value_set must be text']
    if path is not None and not isinstance(path, str):
        return None, None, [f'profile.path: must be text or null (got {type(path).__name__})']
    spec = next((s for s in specs if s['digest'] == dg and s['value_set'] == vs), None)
    if spec is not None:
        return spec, None, []
    missing = [f"profile {pr.get('profile_id')!s:.40} ({vs:.12}, digest {dg[:12]}) is not available with identical content: "
               'import that profile file first']
    if not (path and Path(path).is_file()):
        return None, None, missing
    try:
        entry, _ = registry.stage_file(path)
    except Exception as exc:                       # every failure is a refusal (ProfileError or anything unexpected)
        errs = getattr(exc, 'errors', None) or [f'{type(exc).__name__}: {exc}']
        return None, None, [f'profile file {Path(path).name} refused: ' + '; '.join(map(str, errs))[:200]]
    if entry['digest'] != dg:
        return None, None, [f"profile file {Path(path).name} has digest {entry['digest'][:12]}, the settings require {dg[:12]}"]
    if vs not in entry['value_sets']:
        return None, None, [f"profile file {Path(path).name} has no complete value set {vs!r} (has {', '.join(entry['value_sets'])})"]
    staged = dict(key=f'user:{dg[:12]}:{vs}', kind='v2', path=entry['path'], value_set=vs, digest=dg, builtin=False)
    return staged, entry, []
