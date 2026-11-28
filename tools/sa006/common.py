"""Shared constants and helpers for the SA-006 evidence scripts."""
from __future__ import annotations
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from klayout_power_switch_extractor.resistance.field_analysis import _clean  # noqa: E402

BENCH = ROOT / 'Examples/sa005_benchmarks'
EVID = ROOT / 'docs/SA-006/evidence'
RAW = ROOT / 'validation/sa006'
SA5 = ROOT / 'docs/SA-005/evidence'
FINGERS = dict(PS_NG10=10, PS_NG50=50, PS_NG200=200, PS_NG1000=1000, PS_NG50_TAPER=50, PS_NG200_TAPER=200)
I_PER_FINGER_REF = 0.6e-3          # SA-005 matched-current operating point (A per physical finger)
LOW_DIVISOR = 8                    # declared before the search (declaration.json)
BUDGET = dict(PS_NG10=30, PS_NG50=60, PS_NG200=30)


def currents(name):
    n = FINGERS[name]
    return (I_PER_FINGER_REF * n, I_PER_FINGER_REF * n / LOW_DIVISOR)


def save(name, obj):
    EVID.mkdir(parents=True, exist_ok=True)
    (EVID / name).write_text(json.dumps(_clean(obj), indent=1, default=str), encoding='utf8')
    return EVID / name


def load(name, base=EVID):
    p = base / name
    return json.loads(p.read_text(encoding='utf8')) if p.is_file() else None


def sha256(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def git_head():
    try:
        return subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    except Exception:
        return None


class CpuSampler:
    """Wall time, own CPU time and a sampled lower bound of child-process CPU (ngspice)."""

    def __init__(self, period=0.5):
        import psutil
        self.p = psutil.Process(); self.period = period; self.child = {}; self.peak = 0
        self._stop = threading.Event(); self.t0 = time.time(); self.c0 = self.p.cpu_times()
        self.th = threading.Thread(target=self._run, daemon=True); self.th.start()

    def _run(self):
        import psutil
        while not self._stop.is_set():
            try:
                rss = self.p.memory_info().rss
                for c in self.p.children(recursive=True):
                    try:
                        t = c.cpu_times(); self.child[c.pid] = t.user + t.system; rss += c.memory_info().rss
                    except psutil.Error:
                        pass
                self.peak = max(self.peak, rss)
            except Exception:
                pass
            self._stop.wait(self.period)

    def stop(self):
        self._stop.set(); self.th.join(timeout=5)
        c = self.p.cpu_times()
        return dict(wall_s=time.time() - self.t0, python_cpu_s=(c.user + c.system) - (self.c0.user + self.c0.system),
                    child_cpu_s_sampled_lower_bound=sum(self.child.values()), peak_tree_rss_bytes=self.peak,
                    note='child CPU sampled every 0.5 s from live ngspice processes (lower bound)')
