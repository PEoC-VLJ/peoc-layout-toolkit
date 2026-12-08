"""Operational accounting of the co-design workflow, separate from the closed SA-012 scientific campaign (decision s.3 F1).

Two accounting modes:
  operational              (default) ordinary user evaluations. Never charged to a campaign ledger. Each job gets an
                           independent job record (JSON lines, one line per job start and end); the resource safeguards
                           below apply to every operating point.
  scientific_verification  explicit: obeys the historical SA-012 corrective ledger (docs/SA-012/corrective/ledger.json,
                           closed at 16/16). The ledger is only READ here; with no remaining 'gui_electrical' budget the
                           request is refused before any worker starts. The ledger is never reset, extended or rewritten.

Resource safeguards (operational and scientific): minimum available memory and free disk in the work directory before every
operating point (same reserves as the SA-012 campaign: 2 GB memory, 3 GB disk), a time limit per operating point (<= 1800 s,
enforced by the evaluator), a run-time limit and an additional-memory limit of the worker process tree (enforced by the GUI on
every poll), cooperative cancellation and the worker's own process-tree stop."""
from __future__ import annotations

import json
import os
import shutil
import time
from pathlib import Path

from .family import ROOT

GIB = 2 ** 30
RESERVES = dict(min_available_memory_bytes=2e9, min_free_disk_bytes=3e9)
WORKER_TREE_RSS_BYTES = 8 * GIB              # additional memory of the worker process tree (GUI-enforced, as the Explorer)
LEDGER_PATH = ROOT / 'docs/SA-012/corrective/ledger.json'
MODES = dict(operational='Normal operation (independent job record; not charged to any campaign)',
             scientific_verification='Scientific verification (obeys the closed SA-012 corrective ledger, 16/16)')


def available_memory_bytes():
    try:
        import psutil
        return int(psutil.virtual_memory().available)
    except Exception:
        pass
    if os.name == 'nt':
        try:
            import ctypes

            class MS(ctypes.Structure):
                _fields_ = [('dwLength', ctypes.c_ulong), ('dwMemoryLoad', ctypes.c_ulong), ('ullTotalPhys', ctypes.c_ulonglong),
                            ('ullAvailPhys', ctypes.c_ulonglong), ('ullTotalPageFile', ctypes.c_ulonglong),
                            ('ullAvailPageFile', ctypes.c_ulonglong), ('ullTotalVirtual', ctypes.c_ulonglong),
                            ('ullAvailVirtual', ctypes.c_ulonglong), ('ullAvailExtendedVirtual', ctypes.c_ulonglong)]
            m = MS(); m.dwLength = ctypes.sizeof(MS)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
                return int(m.ullAvailPhys)
        except Exception:
            pass
    return None


def free_disk_bytes(path):
    try:
        p = Path(path)
        while not p.exists() and p != p.parent:
            p = p.parent
        return int(shutil.disk_usage(str(p)).free)
    except Exception:
        return None


def preflight(workdir, reserves=None):
    """-> (reasons, measured). Fails closed: an unreadable quantity is a refusal reason."""
    r = dict(RESERVES, **(reserves or {}))
    mem, disk = available_memory_bytes(), free_disk_bytes(workdir)
    why = []
    if mem is None:
        why.append('available memory could not be read')
    elif mem < r['min_available_memory_bytes']:
        why.append(f"available memory {mem / 1e9:.2f} GB < reserve {r['min_available_memory_bytes'] / 1e9:g} GB")
    if disk is None:
        why.append('free disk space could not be read')
    elif disk < r['min_free_disk_bytes']:
        why.append(f"free disk {disk / 1e9:.2f} GB < reserve {r['min_free_disk_bytes'] / 1e9:g} GB")
    return why, dict(available_memory_bytes=mem, free_disk_bytes=disk, reserves=r)


def tree_rss_bytes(pid):
    """Resident memory of a process and all its descendants (psutil); falls back to the process alone. 0 if unknown."""
    try:
        import psutil
        p = psutil.Process(pid)
        tot = p.memory_info().rss
        for c in p.children(recursive=True):
            try:
                tot += c.memory_info().rss
            except Exception:
                pass
        return int(tot)
    except Exception:
        from ..explorer.service import rss_bytes
        return int(rss_bytes(pid) or 0)


# ------------------------------------------------------------------------------------------------ scientific ledger (read only)
def ledger_state(path=LEDGER_PATH, category='gui_electrical'):
    """-> dict(path, closed, used, cap, remaining, total_used, total_cap) of the historical corrective ledger (read only)."""
    try:
        d = json.loads(Path(path).read_text(encoding='utf8'))
    except (OSError, ValueError) as exc:
        return dict(path=str(path), error=f'{type(exc).__name__}: {exc}', remaining=0, closed=True)
    caps = d.get('caps') or {}
    used = d.get('totals') or {}
    cap, u = caps.get(category, 0), used.get(category, 0)
    tot_u = int(d.get('operating_points_total') or 0)
    tot_cap = caps.get('operating_points_total', 0)
    closed = tot_u >= tot_cap or float(d.get('campaign_wall_s') or 0) >= float(caps.get('campaign_wall_s') or 0)
    return dict(path=str(path), closed=closed, used=u, cap=cap, remaining=0 if closed else max(0, min(cap - u, tot_cap - tot_u)),
                total_used=tot_u, total_cap=tot_cap)


def accounting_refusal(mode, n_points):
    """-> None if the accounting mode allows n_points operating points; else the refusal text (no worker is started)."""
    if mode == 'operational':
        return None
    if mode != 'scientific_verification':
        return f'unknown accounting mode {mode!r}'
    st = ledger_state()
    if st.get('error'):
        return f"scientific verification refused: the SA-012 corrective ledger cannot be read ({st['error']})"
    if st['remaining'] < n_points:
        return (f"scientific verification refused: the SA-012 corrective ledger is closed ({st['total_used']}/{st['total_cap']} "
                f"operating points used; gui_electrical {st['used']}/{st['cap']}). The historical campaign is not reopened; use "
                'Normal operation for ordinary evaluations.')
    return None


# ------------------------------------------------------------------------------------------------ operational job records
def records_path():
    p = os.environ.get('PEOC_CODESIGN_RECORDS')
    return Path(p) if p else Path.home() / '.peoc' / 'codesign' / 'job_records.jsonl'


def record(event, **info):
    """Append one operational job record line (never a campaign ledger). Returns the record (also on a write failure)."""
    rec = dict(schema='peoc.codesign.job_record/1', time=time.strftime('%Y-%m-%dT%H:%M:%S'), event=event, **info)
    try:
        p = records_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, 'a', encoding='utf8', newline='\n') as f:
            f.write(json.dumps(rec, default=str) + '\n')
        rec['_written'] = str(p)
    except OSError as exc:
        rec['_write_error'] = f'{type(exc).__name__}: {exc}'
    return rec
