"""SA-001: reproduce archived benchmarks with wall time and peak memory.

Each case runs in its own process (tools/sa001/run_case.py). A sampler polls
that process and all its children (ngspice, KLayout) every 20 ms and records
the peak of their summed resident set size (RSS). Sampling can miss very short
peaks, so values are lower bounds. Python's own peak working set is also read
from the OS at the end of each case (Windows: peak_wset).

    python tools/sa001/reproduce.py [--cases a,b,...] [--raw validation/sa001]

Writes docs/SA-001/evidence/reproduction.json (summary, committed) and keeps
raw run folders under --raw (git-ignored).
"""
from __future__ import annotations
import argparse
import json
import platform
import subprocess
import sys
import threading
import time
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[2]
ALL = ["dev2_benchmarks", "dev3_distributed", "scaling", "psp_rs_ablation",
       "multifinger_0.3", "multifinger_0.2", "multifinger_0.1"]


def run_measured(case: str, out: Path):
    out.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, str(ROOT / "tools/sa001/run_case.py"), case, str(out)]
    t0 = time.perf_counter()
    proc = psutil.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    peak = {"rss_sum": 0, "python_rss": 0}
    done = threading.Event()

    def sample():
        while not done.is_set():
            try:
                procs = [proc] + proc.children(recursive=True)
                total = 0
                for p in procs:
                    try:
                        rss = p.memory_info().rss
                        total += rss
                        if p.pid == proc.pid:
                            peak["python_rss"] = max(peak["python_rss"], rss)
                    except psutil.Error:
                        pass
                peak["rss_sum"] = max(peak["rss_sum"], total)
            except psutil.Error:
                pass
            time.sleep(0.02)

    th = threading.Thread(target=sample, daemon=True)
    th.start()
    log, _ = proc.communicate()
    done.set()
    th.join()
    wall = time.perf_counter() - t0
    (out / "process.log").write_text(log or "", encoding="utf8")
    result_file = out / "result.json"
    return dict(case=case, exit_code=proc.returncode, wall_s=wall,
                peak_rss_mib_process_tree=peak["rss_sum"] / 2**20,
                peak_rss_mib_python=peak["python_rss"] / 2**20,
                result=json.loads(result_file.read_text()) if result_file.exists() else None,
                log_tail=(log or "")[-3000:] if proc.returncode else "")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", default=",".join(ALL))
    ap.add_argument("--raw", default=str(ROOT / "validation/sa001"))
    ap.add_argument("--summary", default=str(ROOT / "docs/SA-001/evidence/reproduction.json"))
    args = ap.parse_args()
    raw = Path(args.raw)
    rows = []
    for case in args.cases.split(","):
        print("running", case, flush=True)
        row = run_measured(case, raw / case)
        print(f"  exit={row['exit_code']} wall={row['wall_s']:.1f}s peak={row['peak_rss_mib_process_tree']:.0f} MiB", flush=True)
        rows.append(row)
        summary = dict(
            purpose="SA-001 reproduction of archived numerical evidence",
            host=dict(platform=platform.platform(), processor=platform.processor(),
                      cpu_count=psutil.cpu_count(), ram_gib=psutil.virtual_memory().total / 2**30,
                      python=sys.version.split()[0]),
            memory_method="20 ms RSS sampling of the case process tree; lower bound",
            runs=rows)
        Path(args.summary).parent.mkdir(parents=True, exist_ok=True)
        Path(args.summary).write_text(json.dumps(summary, indent=1, default=str), encoding="utf8")


if __name__ == "__main__":
    main()
